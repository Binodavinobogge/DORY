"""DORY's live HUD: the terminal in the middle, the agent's panels around it.

    TTY (the run's log)      | AGENT LOOP     DECIDE -> EXECUTE -> EVIDENCE
                             | ACTIVE MODULE  the tool + the real command
                             | ATTACK SURFACE ports, web paths, TLS, HTTP
                             | EVIDENCE STORE counters from the database

It plugs into Agent(on_event=...): every panel shows what the real run is
doing, nothing is scripted. Drawn with plain ANSI codes (no dependencies).
"""
from __future__ import annotations

import os
import shutil
import socket
import sqlite3
import sys
import threading
import time
from typing import Any, Callable, Optional

from ..offensive.guard import authorize, offensive_enabled
from .canvas import Canvas
from .font import big, big_width
from .sound import SoundPlayer
from .surface import Row, build_surface

# palette: the README colors on a very dark teal background
BG = "#050c0f"
PANEL = "#071418"
STRIP = "#0a1f24"
BORDER = "#15403f"
ACCENT = "#00ffd5"
TEXT = "#d6ece9"
DIM = "#5e8380"
FAINT = "#2c4f4d"
GREEN = "#39ff14"
GREEN_BG = "#0b2f10"
RED = "#ff3355"
AMBER = "#ffb020"
WHITE = "#f2fffd"
OK = "#3aff14"      # good outcomes: its own color, so it stays green in red mode

# OFFENSIVE MODE: every color above gets swapped for its red version
OFFENSIVE_THEME = {
    BG: "#0f0406", PANEL: "#170609", STRIP: "#2e0a10", BORDER: "#5c1620",
    ACCENT: "#ff3b4e", TEXT: "#f5dcdf", DIM: "#a8686f", FAINT: "#5a2a30",
    GREEN: "#ff7a7a", GREEN_BG: "#4a0c14", WHITE: "#fff4f5",
    RED: "#ffd23f",         # errors go yellow, or they'd drown in the red
    "#22b80c": "#b3202f",   # pulse of the active box
    "#2b7a72": "#7a2a33",   # arrows at rest
    "#9cc7c2": "#d99aa1",   # boxes at rest
    "#0f3a2c": "#4a1018",   # flash on a new finding
    "#8fb5b0": "#c99ba0",   # raw tool output
    "#5a1220": "#6b5512",   # REC dot, off
}
ALARM, ALARM_LOW = "#d4142a", "#7d0f1c"   # background of the OFFENSIVE MODE badge

MIN_W, MIN_H = 110, 36
_BRAILLE = 0x2800
_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))  # [row][col]


def spaced(text: str) -> str:
    return " ".join(text.upper())


def brain_label(brain: Any) -> tuple[str, str]:
    """(short label for the header, line under the loop diagram)."""
    name = type(brain).__name__
    if name == "DoryBrain":
        return "DoryBrain · offline", "DoryBrain (if/then rules)"
    if name == "FakeBrain":
        return "FakeBrain · offline", "FakeBrain (fixed order, no AI)"
    model = getattr(brain, "model", None)
    try:
        prov = brain.client.provider.name  # LLMBrain
    except Exception:
        prov = None
    if model:
        who = f"{prov} / {model}" if prov else str(model)
        return f"{name} · {who}", f"{name} ({who})"
    return name, name


# ===================================================================== state
class HudState:
    """Everything the screen shows. Updated by the agent thread (events),
    read by the drawing thread: always under the lock."""

    def __init__(self, target: str, brain: Any, store: Any = None,
                 menu_key: str = "", sound: Optional[SoundPlayer] = None,
                 db_path: Optional[str] = None, pace: Optional[float] = None,
                 offensive: Optional[bool] = None) -> None:
        self.lock = threading.RLock()
        self._pending_beeps: list[str] = []
        # the rule brain decides in microseconds and some tools finish in a few
        # ms: hold each phase on screen for a moment so the loop is readable.
        # DORY_HUD_PACE=0 runs at full speed.
        if pace is None:
            try:
                pace = float(os.environ.get("DORY_HUD_PACE", "1"))
            except ValueError:
                pace = 1.0
        self.pace = max(0.0, pace)
        self.target = target
        self.host = _host_of(target)
        self.ip = ""
        # red mode. The reason always reflects the live authorization. The flag
        # itself is: forced by the caller when it knows this is the offensive run
        # (recon stays green even with the locks open), otherwise auto from the
        # same two checks the offensive tools use (opt-in + authorized target).
        self.auth = authorize(target)
        self.offensive = self.auth.allowed if offensive is None else bool(offensive)
        self.brain_short, self.brain_long = brain_label(brain)
        self.store = store
        self.db_path = db_path or getattr(store, "db_path", None)
        self.run_id = getattr(store, "run_id", "")
        self.menu_key = menu_key
        self.sound = sound
        self.t0 = time.monotonic()
        self.t_end: Optional[float] = None
        self.log: list[tuple[str, str]] = []    # (text, kind)
        self.phase = "idle"                      # idle/decide/execute/evidence/done
        self.phase_t = self.t0
        self.step = 0
        self.max_steps = 12
        self.module = ""
        self.command = ""
        self.module_status = ""                  # running / ok / error
        self.steps: list[tuple[str, str]] = []   # (tool, status)
        self.evidence: list[Any] = []
        self.surface: list[Row] = []
        self.new_rows: dict[tuple, float] = {}   # row -> time it appeared
        self.counts = (0, 0, "")                 # evidence rows, runs, last run
        self.conclusion = ""
        self.done = False
        self._refresh_counts()

    # -- helpers ------------------------------------------------------------
    def _beep(self, name: str) -> None:
        # never touch audio while holding the lock: just remember it, it's
        # sent once the lock is released (see on_event)
        self._pending_beeps.append(name)

    def _flush_beeps(self) -> None:
        with self.lock:
            names, self._pending_beeps = self._pending_beeps, []
        if self.sound is not None:
            for n in names:
                self.sound.play(n)

    def add_log(self, text: str, kind: str = "") -> None:
        with self.lock:
            for line in str(text).split("\n"):
                self.log.append((line, kind or _guess_kind(line)))
            del self.log[:-2000]

    def _refresh_counts(self) -> None:
        rows, runs, last = len(self.evidence), 1 if self.run_id else 0, self.run_id
        if self.db_path and os.path.exists(self.db_path):
            try:
                conn = sqlite3.connect(self.db_path, timeout=2)
                try:
                    rows = conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
                    runs = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
                    r = conn.execute("SELECT run_id FROM runs ORDER BY started_at DESC "
                                     "LIMIT 1").fetchone()
                    last = r[0] if r else last
                finally:
                    conn.close()
            except Exception:
                pass
        self.counts = (rows, runs, last)

    # -- the agent's events --------------------------------------------------
    def on_event(self, name: str, data: dict) -> None:
        self._handle(name, data)
        self._flush_beeps()
        hold = {"start": 0.9, "decide": 0.7, "execute": 0.45, "evidence": 0.8}.get(name, 0.0)
        if hold and self.pace:
            time.sleep(hold * self.pace)   # runs in the agent's thread

    def _handle(self, name: str, data: dict) -> None:
        with self.lock:
            now = time.monotonic()
            if name == "start":
                self.max_steps = data.get("max_steps", self.max_steps)
                self._beep("boot")
            elif name == "decide":
                self.step = data.get("step", self.step + 1)
                self.phase, self.phase_t = "decide", now
                self._beep("decide")
            elif name == "execute":
                self.phase, self.phase_t = "execute", now
                self.module = data.get("tool", "")
                self.command = data.get("command", "")
                self.module_status = "running"
                self._beep("execute")
            elif name == "evidence":
                ev = data.get("evidence")
                self.evidence.append(ev)
                status = getattr(ev, "status", "ok")
                self.steps.append((getattr(ev, "tool", self.module), status))
                self.module_status = "ok" if status == "ok" else "error"
                self.phase, self.phase_t = "evidence", now
                out = (getattr(ev, "data", None) or {}).get("stdout") or ""
                lines = [ln for ln in out.splitlines() if ln.strip()]
                for ln in lines[:10]:
                    self.add_log("          " + ln, "out")
                if len(lines) > 10:
                    self.add_log(f"          ... ({len(lines) - 10} more lines in the evidence)",
                                 "out")
                before = {r.ident() for r in self.surface}
                self.surface = build_surface(self.evidence)
                fresh = [r for r in self.surface if r.ident() not in before]
                for r in fresh:
                    self.new_rows[r.ident()] = now
                self._refresh_counts()
                self._beep("evidence" if status == "ok" else "error")
                if fresh:
                    threading.Timer(0.35, self._found_later).start()
            elif name == "stop":
                self.conclusion = data.get("conclusion") or data.get("reason") or ""
            elif name == "end":
                self.phase, self.phase_t = "done", now
                self.done = True
                self.t_end = now
                self._refresh_counts()
                self._beep("stop")

    def _found_later(self) -> None:
        if self.sound is not None:
            self.sound.play("found")

    def elapsed(self) -> float:
        return (self.t_end or time.monotonic()) - self.t0


def _host_of(target: str) -> str:
    h = target.split("://", 1)[-1].split("/", 1)[0]
    if h.startswith("["):
        return h[1:].split("]", 1)[0]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _guess_kind(line: str) -> str:
    low = line.lower()
    if "-> ok" in low:
        return "ok"
    if "-> error" in low or low.strip().startswith("error"):
        return "err"
    if "thinking:" in low:
        return "think"
    if line.startswith("[DORY]"):
        return "dory"
    if line.startswith("#") or line.startswith("[OK]") or line.startswith("[XX]"):
        return "report"
    return ""


def resolve_async(state: HudState) -> None:
    def _go() -> None:
        try:
            ip = socket.gethostbyname(state.host)
        except Exception:
            ip = ""
        with state.lock:
            state.ip = ip
    threading.Thread(target=_go, daemon=True).start()


# ==================================================================== drawing
def _wrap(text: str, width: int) -> list[str]:
    if width <= 0:
        return []
    if not text:
        return [""]
    return [text[i:i + width] for i in range(0, len(text), width)]


class Painter:
    def __init__(self, c: Canvas, t: float) -> None:
        self.c, self.t = c, t

    def panel(self, x: int, y: int, w: int, h: int, title: str, meta: str = "",
              title_fg: str = ACCENT, dots: bool = False) -> tuple[int, int, int, int]:
        """Framed panel with a title strip. Returns the content box."""
        c = self.c
        c.fill(x, y, w, h, PANEL)
        c.put(x, y, "┌" + "─" * (w - 2) + "┐", BORDER)
        for yy in range(y + 1, y + h - 1):
            c.put(x, yy, "│", BORDER)
            c.put(x + w - 1, yy, "│", BORDER)
        c.put(x, y + h - 1, "└" + "─" * (w - 2) + "┘", BORDER)
        c.fill(x + 1, y + 1, w - 2, 1, STRIP)
        c.put(x + 1, y + 2, "─" * (w - 2), BORDER)
        # bright corner accents, like the video
        c.put(x, y, "┏━━", ACCENT)
        c.put(x, y + 1, "┃", ACCENT)
        c.put(x + w - 3, y + h - 1, "━━┛", ACCENT)
        c.put(x + w - 1, y + h - 2, "┃", ACCENT)
        tx = x + 2
        if dots:
            tx = c.put(tx, y + 1, "●", RED)
            tx = c.put(tx + 1, y + 1, "●", FAINT)
            tx = c.put(tx + 1, y + 1, "●", FAINT) + 2
        tx = c.put(tx, y + 1, spaced(title) if not dots else title, title_fg, bold=True)
        if meta:
            meta = meta[: max(0, w - (tx - x) - 4)]
            c.put(x + w - 2 - len(meta), y + 1, meta, DIM)
        return x + 2, y + 3, w - 4, h - 4

    def box(self, x: int, y: int, w: int, label: str, active: bool) -> None:
        c = self.c
        if active:
            pulse = GREEN if int(self.t * 2.5) % 2 == 0 else "#22b80c"
            c.fill(x, y, w, 3, GREEN_BG)
            c.put(x, y, "┏" + "━" * (w - 2) + "┓", pulse)
            c.put(x, y + 1, "┃", pulse)
            c.put(x + w - 1, y + 1, "┃", pulse)
            c.put(x, y + 2, "┗" + "━" * (w - 2) + "┛", pulse)
            lab = spaced(label)
            c.put(x + (w - len(lab)) // 2, y + 1, lab, GREEN, bold=True)
        else:
            c.put(x, y, "┌" + "─" * (w - 2) + "┐", BORDER)
            c.put(x, y + 1, "│", BORDER)
            c.put(x + w - 1, y + 1, "│", BORDER)
            c.put(x, y + 2, "└" + "─" * (w - 2) + "┘", BORDER)
            lab = spaced(label)
            c.put(x + (w - len(lab)) // 2, y + 1, lab, "#9cc7c2")

    def dotted(self, x0: float, y0: float, x1: float, y1: float, fg: str,
               every: int = 3, arrow: str = "") -> None:
        """Dotted line with braille dots (2x4 dots per cell): the dashed
        arrows of the loop diagram."""
        grid: dict[tuple[int, int], int] = {}
        sx0, sy0, sx1, sy1 = x0 * 2, y0 * 4, x1 * 2, y1 * 4
        n = int(max(abs(sx1 - sx0), abs(sy1 - sy0))) or 1
        for i in range(0, n + 1):
            if (i // every) % 2:
                continue
            px = round(sx0 + (sx1 - sx0) * i / n)
            py = round(sy0 + (sy1 - sy0) * i / n)
            cx, cy = px // 2, py // 4
            grid[(cx, cy)] = grid.get((cx, cy), 0) | _DOTS[py % 4][px % 2]
        end = (int(sx1) // 2, int(sy1) // 4)
        for (cx, cy), bits in grid.items():
            if arrow and (cx, cy) == end:
                continue
            self.c.put(cx, cy, chr(_BRAILLE + bits), fg)
        if arrow:
            self.c.put(end[0], end[1], arrow, fg)


def render(state: HudState, width: int, height: int, t: Optional[float] = None) -> Canvas:
    """Draws the whole HUD on a canvas width x height."""
    t = time.monotonic() if t is None else t
    c = Canvas(width, height, BG, theme=OFFENSIVE_THEME if state.offensive else None)
    p = Painter(c, t)
    with state.lock:
        if width < MIN_W or height < MIN_H:
            _too_small(c, width, height)
            return c
        _header(c, state, t)
        body_y, body_h = 2, height - 4
        rw = max(46, min(76, int(width * 0.34)))
        lw = width - rw - 1
        _tty(p, state, 0, body_y, lw, body_h, width, height)
        x = lw + 1
        compact = body_h < 44
        tiny = body_h < 36
        hl = 16 if not compact else 12 if tiny else 13
        hm = 10 if body_h >= 38 else 7 if tiny else 8
        he = 8 if body_h >= 36 else 6
        hs = body_h - hl - hm - he
        y = body_y
        _loop(p, state, x, y, rw, hl, compact)
        y += hl
        _module(p, state, x, y, rw, hm, big_text=hm >= 10, t=t)
        y += hm
        _surface(p, state, x, y, rw, hs, t)
        y += hs
        _store(p, state, x, y, rw, he, big_digits=he >= 8)
        _footer(c, state, width, height, lw, rw, t)
    return c


def _too_small(c: Canvas, w: int, h: int) -> None:
    msg = [f"DORY HUD needs at least {MIN_W}x{MIN_H} characters",
           f"this terminal is {w}x{h}: maximize the window or shrink the font",
           "(the run keeps going in the meantime)"]
    for i, m in enumerate(msg):
        c.put(max(0, (w - len(m)) // 2), h // 2 - 1 + i, m[:w], ACCENT if i == 0 else DIM)


def _header(c: Canvas, s: HudState, t: float) -> None:
    w = c.w
    x = c.put(2, 0, "D O R Y", ACCENT, bold=True)
    if s.offensive:
        x = c.put(x + 3, 0, " OFFENSIVE MODE ", WHITE, bold=True,
                  bg=ALARM if int(t * 2) % 2 == 0 else ALARM_LOW)
    else:
        x = c.put(x + 4, 0, "// LIVE SESSION", DIM, bold=True)
    x = c.put(x + 4, 0, "TARGET ", DIM, bold=True)
    x = c.put(x, 0, s.host, WHITE, bold=True)
    if s.ip and s.ip != s.host:
        x = c.put(x, 0, " → ", DIM)
        x = c.put(x, 0, s.ip, WHITE, bold=True)
    x = c.put(x + 4, 0, "BRAIN ", DIM, bold=True)
    c.put(x, 0, s.brain_short, WHITE, bold=True, clip=w - 24)
    el = s.elapsed()
    timer = f"{int(el // 60):02d}:{el % 60:04.1f}"
    tx = w - 2 - len(timer)
    if s.done:
        c.put(tx - 10, 0, "■ DONE", OK, bold=True)
    else:
        dot = RED if int(t * 2) % 2 == 0 else "#5a1220"
        c.put(tx - 9, 0, "●", dot)
        c.put(tx - 7, 0, "REC", RED, bold=True)
    c.put(tx, 0, timer, TEXT, bold=True)
    c.hline(2, 1, w - 4, "─", BORDER)
    if s.offensive:
        c.put(5, 1, f" {s.auth.reason} ", ACCENT, bold=True, clip=w - 4)


def _tty(p: Painter, s: HudState, x: int, y: int, w: int, h: int,
         tw: int, th: int) -> None:
    meta = f"{tw}×{th} · live · run {s.run_id}" if s.run_id else f"{tw}×{th} · live"
    cx, cy, cw, ch = p.panel(x, y, w, h, "TTY0 :: python -m dory", meta, dots=True)
    rows: list[tuple[str, str]] = []
    for text, kind in s.log:
        for part in _wrap(text, cw):
            rows.append((part, kind))
    rows = rows[-ch:]
    colors = {"ok": TEXT, "err": RED, "think": DIM, "out": "#8fb5b0",
              "report": TEXT, "prompt": TEXT, "dory": TEXT, "": TEXT}
    for i, (text, kind) in enumerate(rows):
        yy = cy + i
        if kind == "prompt" and text.startswith("dory>"):
            xx = p.c.put(cx, yy, "dory>", GREEN)
            p.c.put(xx, yy, text[5:], TEXT)
            continue
        if text.startswith("[DORY]"):
            xx = p.c.put(cx, yy, "[DORY]", ACCENT)
            p.c.put(xx, yy, text[6:], colors.get(kind, TEXT))
            continue
        if kind in ("ok", "err") and "->" in text:
            head, _, rest = text.partition("->")
            word, _, tail = rest.strip().partition(":")
            xx = p.c.put(cx, yy, head + "-> ", DIM)
            xx = p.c.put(xx, yy, word, OK if kind == "ok" else RED, bold=True)
            p.c.put(xx, yy, ":" + tail, TEXT, clip=cx + cw)
            continue
        p.c.put(cx, yy, text, colors.get(kind, TEXT), clip=cx + cw)
    # blinking cursor while it runs
    if not s.done and len(rows) < ch and int(p.t * 2) % 2 == 0:
        p.c.put(cx, cy + len(rows), "█", ACCENT)


def _loop(p: Painter, s: HudState, x: int, y: int, w: int, h: int, compact: bool) -> None:
    cx, cy, cw, ch = p.panel(x, y, w, h, "AGENT LOOP", f"agent · step {s.step}" if s.step else "agent")
    bw = 19
    top = cy + (0 if compact else 1)
    dx = cx + (cw - bw) // 2
    gap = 1 if compact else 2
    by = top + 3 + gap
    ex_x = cx + cw - bw
    ev_x = cx
    phase = s.phase
    # dashed arrows: EVIDENCE -> DECIDE, DECIDE -> EXECUTE, EXECUTE -> EVIDENCE
    lit = {"decide": "ev2de", "execute": "de2ex", "evidence": "ex2ev"}.get(phase, "")
    col = lambda k: ACCENT if k == lit else "#2b7a72"  # noqa: E731
    # coordinates in cells (fractions = inside the cell); arrows on the end
    p.dotted(ev_x + 7.5, by - 0.15, dx - 1.5, top + 1.6, col("ev2de"), arrow="◥")
    p.dotted(dx + bw + 1.5, top + 1.6, ex_x + bw - 7.5, by - 0.15, col("de2ex"), arrow="◢")
    mid = by + 1
    xx = ev_x + bw + 1
    while xx < ex_x - 1:
        p.c.put(xx, mid, "-" if (xx // 2) % 2 == 0 else " ", col("ex2ev"))
        xx += 1
    p.c.put(ev_x + bw, mid, "◂", col("ex2ev"))
    p.box(dx, top, bw, "DECIDE", phase == "decide")
    p.box(ev_x, by, bw, "EVIDENCE", phase == "evidence")
    p.box(ex_x, by, bw, "EXECUTE", phase == "execute")
    ly = by + 3 + (0 if compact else 1)
    lab = "BRAIN: " + s.brain_long
    if ly + 1 >= cy + ch:          # tiny terminal: only the step line
        ly -= 1
    else:
        p.c.put(cx + max(0, (cw - len(lab)) // 2), ly, lab[:cw], DIM)
    if s.done:
        st = f"done · {len(s.steps)} steps"
    elif s.step:
        st = f"step {s.step}" + (f" · {s.module}" if s.module and phase != "decide" else " · thinking")
    else:
        st = "booting"
    p.c.put(cx + max(0, (cw - len(st)) // 2), ly + 1, st[:cw], WHITE, bold=True)


def _module(p: Painter, s: HudState, x: int, y: int, w: int, h: int,
            big_text: bool, t: float) -> None:
    cx, cy, cw, ch = p.panel(x, y, w, h, "ACTIVE MODULE", "chosen by brain")
    yy = cy
    if not s.module:
        p.c.put(cx, yy, "waiting for the brain...", DIM)
        return
    if big_text and big_width(s.module) <= cw:
        for row in big(s.module):
            p.c.put(cx, yy, row, GREEN, bold=True)
            yy += 1
    else:
        p.c.put(cx, yy, s.module, GREEN, bold=True)
        yy += 1
    xx = p.c.put(cx, yy, "$ ", GREEN)
    p.c.put(xx, yy, s.command, TEXT, clip=cx + cw)
    yy += 2 if h >= 10 else 1
    if yy >= cy + ch:
        yy = cy + ch - 1
    if s.module_status == "running":
        label, fg = "RUNNING · " + ("." * (1 + int(t * 3) % 3)).ljust(3), ACCENT
    elif s.module_status == "ok":
        label, fg = "OK · EVIDENCE SAVED", OK
    else:
        label, fg = "ERROR · EVIDENCE SAVED", RED
    xx = p.c.put(cx, yy, label, fg, bold=True) + 2
    bw = cx + cw - xx
    if bw > 4:
        if s.module_status == "running":
            pos = int((t - s.phase_t) * 18) % (bw + 8) - 8
            for i in range(bw):
                on = pos <= i < pos + 8
                p.c.put(xx + i, yy, "▬" if on else "─", ACCENT if on else FAINT)
        else:
            p.c.put(xx, yy, "▬" * bw, fg)


def _surface(p: Painter, s: HudState, x: int, y: int, w: int, h: int, t: float) -> None:
    cx, cy, cw, ch = p.panel(x, y, w, h, "ATTACK SURFACE", s.host)
    rows = s.surface
    if ch <= 0:
        return
    if not rows:
        p.c.put(cx, cy, "nothing found yet" if not s.done else "nothing exposed found", DIM)
        return
    shown = rows[: ch] if len(rows) <= ch else rows[: ch - 1]
    for i, r in enumerate(shown):
        yy = cy + i
        age = t - s.new_rows.get(r.ident(), -99)
        if age < 1.6:
            p.c.fill(cx - 1, yy, cw + 2, 1, "#0f3a2c" if int(age * 6) % 2 == 0 else PANEL)
        xx = p.c.put(cx, yy, r.kind.ljust(6), ACCENT)
        xx = p.c.put(xx, yy, r.key.ljust(max(5, len(r.key) + 1)), GREEN)
        xx = p.c.put(xx, yy, r.value, WHITE, clip=cx + cw)
        if r.note and xx + 2 < cx + cw:
            p.c.put(xx + 1, yy, r.note, AMBER if r.hot else DIM, clip=cx + cw)
    if len(rows) > len(shown):
        p.c.put(cx, cy + ch - 1, f"+{len(rows) - len(shown)} more in the evidence", DIM)


def _store(p: Painter, s: HudState, x: int, y: int, w: int, h: int, big_digits: bool) -> None:
    label = "dory.db · sqlite" if s.db_path else "evidence.jsonl"
    cx, cy, cw, ch = p.panel(x, y, w, h, "EVIDENCE STORE", label)
    rows, runs, last = s.counts
    if big_digits:
        a, b = big(str(rows)), big(str(runs))
        for i in range(3):
            p.c.put(cx, cy + i, a[i], ACCENT, bold=True)
            p.c.put(cx + 15, cy + i, b[i], ACCENT, bold=True)
        ly = cy + 3
    else:
        p.c.put(cx, cy, str(rows), ACCENT, bold=True)
        p.c.put(cx + 15, cy, str(runs), ACCENT, bold=True)
        ly = cy + 1
    p.c.put(cx, ly, "EVIDENCE ROWS", DIM, bold=True)
    p.c.put(cx + 15, ly, "RUNS", DIM, bold=True)
    lx = cx + 25
    if lx + 10 < cx + cw:
        p.c.put(lx, cy + (1 if big_digits else 0), "LAST RUN", DIM, bold=True)
        p.c.put(lx, cy + (2 if big_digits else 1), str(last), TEXT, clip=cx + cw)


def _footer(c: Canvas, s: HudState, w: int, h: int, lw: int, rw: int, t: float) -> None:
    y = h - 2
    key = f"[{s.menu_key}] AGENT" if s.menu_key else "AGENT"
    x = c.put(2, y, key, GREEN, bold=True) + 3
    parts = [("brain decides", "decide"), ("tool runs", "execute"),
             ("evidence saved", "evidence"), ("repeat", "decide")]
    if s.done:
        tail = "run complete" + (f": {s.conclusion}" if s.conclusion else "")
        c.put(x, y, tail, WHITE, bold=True, clip=lw - 1)
        c.put(x, y + 1, "press enter to go back", DIM)
    else:
        x = c.put(x, y, "autonomous loop: ", TEXT, bold=True)
        for i, (word, ph) in enumerate(parts):
            on = s.phase == ph and (i < 3 or s.phase == "decide" and s.step > 1 and i == 3)
            x = c.put(x, y, word, GREEN if on else TEXT, bold=True, clip=lw - 1)
            if i < 3:
                x = c.put(x, y, " → ", DIM, clip=lw - 1)
        c.put(2, y + 1, "Ctrl+C stops the run · DORY_SOUND=0 mutes", FAINT)
    # right: one segment per step, colored by outcome
    bx, bw = lw + 1, rw
    n = max(len(s.steps) + (0 if s.done else 1), 1)
    seg = max(1, bw // n)
    for i in range(n):
        if i < len(s.steps):
            fg = OK if s.steps[i][1] == "ok" else RED
            name = s.steps[i][0]
        else:
            fg = ACCENT if int(t * 3) % 2 == 0 else FAINT
            name = "..."
        sx = bx + i * seg
        width = seg - 1 if i < n - 1 else bw - i * seg
        c.put(sx, y, "▬" * max(1, width), fg)
        c.put(sx, y + 1, name[: max(1, width)], DIM)


# ===================================================================== screen
class Screen:
    """Takes over the terminal (alternate screen), redraws ~12 times a second
    and gives it back exactly as it was."""

    def __init__(self, state: HudState, out=None, fps: float = 12.0) -> None:
        self.state = state
        self.out = out or sys.stdout
        self.fps = fps
        self._stop = threading.Event()
        self._prev: list[str] = []
        self._size = (0, 0)
        self._thread: Optional[threading.Thread] = None
        self.error = ""   # last drawing error, printed after the HUD closes

    def __enter__(self) -> "Screen":
        if os.name == "nt":
            from ..banner import _enable_windows_ansi
            _enable_windows_ansi()
        self.out.write("\033[?1049h\033[?25l\033[2J")
        self.out.flush()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
        self.out.write("\033[0m\033[?25h\033[2J\033[?1049l")
        self.out.flush()

    def draw(self) -> None:
        size = shutil.get_terminal_size((140, 44))
        w, h = size.columns, size.lines
        if (w, h) != self._size:
            self._size, self._prev = (w, h), []
            self.out.write("\033[0m\033[2J")
        lines = render(self.state, w, h).lines()
        buf = []
        for y, line in enumerate(lines):
            if y >= len(self._prev) or self._prev[y] != line:
                buf.append(f"\033[{y + 1};1H{line}")
        buf.append("\033[1;1H")
        self._prev = lines
        if len(buf) > 1:
            self.out.write("".join(buf))
            self.out.flush()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.draw()
            except Exception as e:
                if not self.error:
                    import traceback
                    self.error = f"{type(e).__name__}: {e}\n" + traceback.format_exc(limit=4)
            self._stop.wait(1.0 / self.fps)


def hud_supported(stream=None) -> bool:
    """True if this terminal can show the HUD (tty, Unicode, big enough)."""
    stream = stream or sys.stdout
    if os.environ.get("DORY_NO_HUD", "").strip() not in ("", "0"):
        return False
    if not (hasattr(stream, "isatty") and stream.isatty() and sys.stdin.isatty()):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    from ..banner import _can_encode
    return _can_encode("┏━█▀▄⠿◤◢▬●→·×", stream)


# ======================================================================= run
def screen_error(scope: dict) -> str:
    scr = scope.get("screen")
    return getattr(scr, "error", "") if scr is not None else ""


def run_with_hud(agent_factory: Callable[[Callable[[str], None],
                                          Callable[[str, dict], None],
                                          threading.Event], Any],
                 target: str, objective: str, brain: Any, store: Any,
                 menu_key: str = "", intro: Optional[list[str]] = None,
                 sound: bool = True, music: bool = True,
                 wait_enter: bool = True, input_fn: Callable[[str], str] = input,
                 offensive: Optional[bool] = None) -> str:
    """Runs an agent inside the HUD and returns the agent's report.

    agent_factory(log, on_event, cancel) must return a ready Agent.
    `offensive` forces red mode on (the confirmed offensive run) or off (recon);
    left as None, the HUD decides from the authorization.
    """
    player = SoundPlayer(enabled=sound, music=music)
    state = HudState(target, brain, store=store, menu_key=menu_key, sound=player,
                     offensive=offensive)
    resolve_async(state)
    for line in intro or []:
        state.add_log(line, "prompt")
    if state.offensive:
        state.add_log(f"[DORY] OFFENSIVE MODE on: {state.auth.reason}")
    elif offensive_enabled():   # they asked for it: say why the HUD isn't red
        state.add_log(f"[DORY] offensive mode stays off: {state.auth.reason}")
    cancel = threading.Event()
    agent = agent_factory(state.add_log, state.on_event, cancel)
    result: dict[str, Any] = {}

    def _work() -> None:
        try:
            result["report"] = agent.run(objective=objective, target=target)
        except BaseException as e:  # shown in the HUD, re-raised after
            result["error"] = e
            state.add_log(f"error: {e}", "err")
            state.on_event("end", {})

    worker = threading.Thread(target=_work, daemon=True)
    player.start_music()
    try:
        with Screen(state) as screen:
            worker.start()
            try:
                while worker.is_alive():
                    worker.join(0.1)
                if result.get("report"):
                    state.add_log("")
                    state.add_log(result["report"], "report")
                if wait_enter:
                    time.sleep(0.4)
                    try:
                        input_fn("")
                    except EOFError:
                        pass
            except KeyboardInterrupt:
                cancel.set()
                agent.interrupt()
                raise
    finally:
        player.close()
        if screen_error(locals()):
            sys.stderr.write("\n[DORY] the HUD hit a drawing error (the run itself went on):\n"
                             + screen_error(locals()) + "\n"
                             "  run with --no-hud or DORY_NO_HUD=1 meanwhile, and report it.\n")
    if "error" in result:
        raise result["error"]
    return result.get("report", "")
