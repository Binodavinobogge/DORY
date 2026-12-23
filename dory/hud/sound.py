"""HUD sound effects: blips, key ticks, chimes and a low beat in the background.

Everything is synthesized here with the standard library (math + wave), the
first time, into a cache folder. Nothing is downloaded, no audio files in the
repo. The same palette as the DORY tech-run video: A minor, 100 BPM, kick +
sub bass + hats under, short sine blips (~1.3 kHz) and key ticks on top.

Playback, still without dependencies:
  - Windows: winsound for the background loop, MCI (winmm via ctypes) for the
    effects, so the two can play together
  - macOS: afplay        - Linux: paplay / pw-play / aplay (the first found)
  - anything else: silence (the HUD works the same)

Turn it all off with DORY_SOUND=0 (or --mute), only the music with
DORY_MUSIC=0 (or --no-music).
"""
from __future__ import annotations

import math
import os
import queue
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from typing import Callable, Optional

RATE = 22050
_VERSION = "2"  # bump when the sounds change, so the cache is rebuilt
BPM = 100
BEAT = 60.0 / BPM


# ------------------------------------------------------------------ synth
def _tone(freq: float, dur: float, vol: float = 0.5, decay: float = 2.0,
          freq_end: Optional[float] = None, harmonics: float = 0.0) -> list[float]:
    n = int(dur * RATE)
    out, phase = [], 0.0
    for i in range(n):
        f = freq if freq_end is None else freq + (freq_end - freq) * i / n
        phase += 2 * math.pi * f / RATE
        s = math.sin(phase) + harmonics * math.sin(2 * phase) * 0.5
        a = min(1.0, i / (0.003 * RATE)) * math.exp(-decay * i / RATE * 4)
        out.append(vol * s * a)
    return out


def _noise(dur: float, vol: float, decay: float, hp: bool = True,
           seed: int = 7) -> list[float]:
    rnd = random.Random(seed)
    n = int(dur * RATE)
    out, prev = [], 0.0
    for i in range(n):
        x = rnd.uniform(-1, 1)
        y = x - prev if hp else (prev + x) * 0.5  # crude high/low pass
        prev = x
        out.append(vol * y * math.exp(-decay * i / RATE))
    return out


def _mix(dst: list[float], src: list[float], at: float) -> None:
    start = int(at * RATE)
    if len(dst) < start + len(src):
        dst.extend([0.0] * (start + len(src) - len(dst)))
    for i, s in enumerate(src):
        dst[start + i] += s


def _kick() -> list[float]:
    return _tone(110, 0.35, 0.9, 2.2, freq_end=42)


def _key_ticks(count: int, gap: float, seed: int = 3) -> list[float]:
    rnd = random.Random(seed)
    out: list[float] = []
    for k in range(count):
        tick = _tone(1900 + rnd.uniform(-60, 60), 0.018, 0.22, 25)
        _mix(out, _noise(0.012, 0.15, 300, seed=seed + k), 0)
        _mix(out, tick, k * gap + rnd.uniform(0, gap * 0.3))
    return out


def _sounds() -> dict[str, list[float]]:
    s: dict[str, list[float]] = {}
    # boot: kick + rising sweep, the "session is live" moment
    boot = _kick()
    _mix(boot, _tone(220, 0.7, 0.25, 0.6, freq_end=880, harmonics=0.3), 0.05)
    _mix(boot, _tone(1320, 0.12, 0.25, 6), 0.65)
    s["boot"] = boot
    # decide: the brain is thinking -> two soft high blips
    dec = _tone(1320, 0.07, 0.30, 9)
    _mix(dec, _tone(1760, 0.07, 0.22, 9), 0.08)
    s["decide"] = dec
    # execute: the command gets "typed" -> key ticks + a low thump
    ex = _key_ticks(9, 0.05)
    _mix(ex, _tone(82, 0.25, 0.6, 3), 0.0)
    s["execute"] = ex
    # found: something new on the attack surface -> one bright blip
    s["found"] = _tone(2093, 0.09, 0.22, 7, harmonics=0.2)
    # evidence: saved -> rising two-note chime (A5 -> E6)
    ev = _tone(880, 0.16, 0.32, 3.5, harmonics=0.2)
    _mix(ev, _tone(1318.5, 0.26, 0.30, 2.5, harmonics=0.2), 0.09)
    s["evidence"] = ev
    # error: low buzz
    s["error"] = _tone(147, 0.28, 0.35, 2.5, harmonics=0.9)
    # stop: the run is over -> descending arpeggio, A minor
    st: list[float] = []
    for k, f in enumerate((1318.5, 1046.5, 880, 659.3)):
        _mix(st, _tone(f, 0.35, 0.26, 2.5, harmonics=0.2), k * 0.11)
    _mix(st, _kick(), 0.44)
    s["stop"] = st
    # background loop: 4 bars at 100 BPM, kick on the beat, hats on the
    # off-beat, sub bass on A (55 Hz) moving to F and G
    bars = 4
    loop: list[float] = [0.0] * int(bars * 4 * BEAT * RATE)
    bass_notes = [55.0, 55.0, 43.65, 49.0]
    for b in range(bars):
        for q in range(4):
            t = (b * 4 + q) * BEAT
            _mix(loop, [x * 0.55 for x in _kick()], t)
            _mix(loop, _noise(0.05, 0.06, 90, seed=b * 4 + q), t + BEAT / 2)
        _mix(loop, _tone(bass_notes[b], 4 * BEAT, 0.22, 0.15), b * 4 * BEAT)
    del loop[int(bars * 4 * BEAT * RATE):]
    s["loop"] = loop
    return s


# loudness of each sound after normalizing: the beat stays under the effects
_GAIN = {"boot": 0.85, "decide": 0.5, "execute": 0.6, "found": 0.45,
         "evidence": 0.7, "error": 0.6, "stop": 0.8, "loop": 0.33}


def _write_wav(path: str, samples: list[float], gain: float = 0.9) -> None:
    peak = max(1e-9, max((abs(x) for x in samples), default=1.0))
    frames = b"".join(struct.pack("<h", int(max(-1, min(1, x / peak)) * 32000 * gain))
                      for x in samples)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)


def sound_dir() -> str:
    return os.path.join(tempfile.gettempdir(), f"dory-sfx-v{_VERSION}")


def build_sounds(directory: Optional[str] = None) -> dict[str, str]:
    """Creates the .wav files (only once). Returns name -> path."""
    directory = directory or sound_dir()
    os.makedirs(directory, exist_ok=True)
    paths = {}
    synth: Optional[dict[str, list[float]]] = None
    for name in ("boot", "decide", "execute", "found", "evidence", "error", "stop", "loop"):
        p = os.path.join(directory, name + ".wav")
        if not os.path.exists(p):
            if synth is None:
                synth = _sounds()
            tmp = p + ".tmp"
            _write_wav(tmp, synth[name], _GAIN[name])
            os.replace(tmp, p)
        paths[name] = p
    return paths


# ----------------------------------------------------------------- player
def _env_on(name: str) -> bool:
    return os.environ.get(name, "1").strip().lower() not in ("0", "no", "off", "false")


class SoundPlayer:
    """Plays the HUD effects. Never raises and never blocks: no audio = silence.

    Every audio call (winsound, MCI, afplay...) runs on ONE background thread
    fed by a queue. The agent and the screen only drop a name in the queue, so
    a slow or stuck sound driver can never freeze the run or the HUD (on
    Windows that's exactly what happened when the effects were played inline).
    """

    def __init__(self, enabled: bool = True, music: bool = True) -> None:
        self.enabled = enabled and _env_on("DORY_SOUND")
        self.music = music and _env_on("DORY_MUSIC")
        self.paths: dict[str, str] = {}
        self._backend: Optional[Callable[[str], None]] = None
        self._loop_proc: Optional[subprocess.Popen] = None
        self._loop_stop = threading.Event()
        self._mci_n = 0
        self._music_on = False
        self._last: dict[str, float] = {}
        self._queue: "queue.Queue[tuple[str, str]]" = queue.Queue(maxsize=32)
        self._worker: Optional[threading.Thread] = None
        if not self.enabled:
            return
        try:
            self.paths = build_sounds()
            self._backend = self._pick_backend()
        except Exception:
            self._backend = None
        if self._backend is None:
            self.enabled = False
            return
        self._worker = threading.Thread(target=self._work, name="dory-sound", daemon=True)
        self._worker.start()

    @property
    def backend_name(self) -> str:
        return getattr(self, "_name", "none")

    # the audio thread ------------------------------------------------------
    def _work(self) -> None:
        while True:
            kind, arg = self._queue.get()
            if kind == "quit":
                return
            try:
                if kind == "play" and self._backend is not None:
                    self._backend(arg)
                elif kind == "music_on":
                    self._music_start_now(arg)
                elif kind == "music_off":
                    self._music_stop_now()
                elif kind == "close":
                    self._music_stop_now()
                    self._close_now()
            except Exception:
                pass

    def _send(self, kind: str, arg: str = "") -> None:
        if self._worker is None:
            return
        try:
            self._queue.put_nowait((kind, arg))
        except queue.Full:
            pass  # the driver is behind: skip this sound, never wait

    # backends (called only from the audio thread) ---------------------------
    def _pick_backend(self) -> Optional[Callable[[str], None]]:
        if sys.platform.startswith("win"):
            try:
                import ctypes
                self._mci = ctypes.windll.winmm.mciSendStringW  # type: ignore[attr-defined]
                self._name = "winmm"
                return self._play_win
            except Exception:
                return None
        for cmd in (["afplay"], ["paplay"], ["pw-play"], ["aplay", "-q"]):
            if shutil.which(cmd[0]):
                self._cmd = cmd
                self._name = cmd[0]
                return self._play_cmd
        return None

    def _play_cmd(self, path: str) -> None:
        subprocess.Popen(self._cmd + [path], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)

    def _play_win(self, path: str) -> None:
        self._mci_n = (self._mci_n + 1) % 8      # 8 voices that can overlap
        alias = f"dory{self._mci_n}"
        self._mci(f"close {alias}", None, 0, None)
        err = self._mci(f'open "{path}" type waveaudio alias {alias}', None, 0, None)
        if err == 0:
            self._mci(f"play {alias}", None, 0, None)
        elif not self._music_on:
            # MCI not available: winsound plays one sound at a time, fine
            # when there is no background beat to keep going
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC
                               | winsound.SND_NODEFAULT)

    def _music_start_now(self, path: str) -> None:
        if sys.platform.startswith("win"):
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC
                               | winsound.SND_LOOP | winsound.SND_NODEFAULT)
            return
        self._loop_stop.clear()

        def _run() -> None:
            while not self._loop_stop.is_set():
                try:
                    self._loop_proc = subprocess.Popen(
                        self._cmd + [path], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
                    self._loop_proc.wait()
                except Exception:
                    return
        threading.Thread(target=_run, daemon=True).start()

    def _music_stop_now(self) -> None:
        if sys.platform.startswith("win"):
            import winsound
            winsound.PlaySound(None, 0)
            return
        self._loop_stop.set()
        if self._loop_proc and self._loop_proc.poll() is None:
            self._loop_proc.terminate()

    def _close_now(self) -> None:
        if sys.platform.startswith("win") and getattr(self, "_mci", None):
            for i in range(8):
                self._mci(f"close dory{i}", None, 0, None)

    # api (any thread, returns at once) ---------------------------------------
    def play(self, name: str, min_gap: float = 0.06) -> None:
        if not self.enabled or name not in self.paths:
            return
        now = time.monotonic()
        if now - self._last.get(name, 0.0) < min_gap:
            return  # don't machine-gun the same sound
        self._last[name] = now
        self._send("play", self.paths[name])

    def start_music(self) -> None:
        if not (self.enabled and self.music and "loop" in self.paths):
            return
        self._music_on = True
        self._send("music_on", self.paths["loop"])

    def stop_music(self) -> None:
        self._music_on = False
        self._send("music_off")

    def close(self, timeout: float = 1.0) -> None:
        """Stops everything. Waits at most `timeout` seconds, then lets go."""
        if self._worker is None:
            return
        self._music_on = False
        self._send("close")
        self._send("quit")
        self._worker.join(timeout)
        self._worker = None
