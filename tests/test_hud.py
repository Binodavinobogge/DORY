"""Tests for the live HUD (python -m dory.hud and menu options 1-3)."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.agent import Agent
from dory.brain.dory_brain import DoryBrain
from dory.evidence import Evidence, EvidenceStore
from dory.hud import app
from dory.hud.font import big, big_width
from dory.hud.sound import SoundPlayer, build_sounds
from dory.hud.surface import build_surface, rows_from_evidence
from dory.tools.base import Tool, ToolResult
from dory.tools.command_tool import CommandTool

NMAP_OUT = """Starting Nmap 7.94SVN
PORT    STATE SERVICE  VERSION
22/tcp  open  ssh      OpenSSH 9.6p1 Ubuntu 3ubuntu13
80/tcp  open  http     Apache httpd 2.4.58 ((Ubuntu))
443/tcp open  ssl/http Apache httpd 2.4.58
8080/tcp closed http-proxy
"""


class FakeTool(Tool):
    def __init__(self, name, data):
        self.name, self._data = name, data

    def run(self, target, **params):
        return ToolResult("ok", f"{self.name} done", data=self._data)


class TestSurface(unittest.TestCase):
    def test_nmap_ports(self):
        rows = rows_from_evidence(Evidence("nmap", "x", "ok", "", data={"stdout": NMAP_OUT}))
        self.assertEqual([(r.kind, r.key, r.value) for r in rows],
                         [("PORT", "22", "ssh"), ("PORT", "80", "http"),
                          ("PORT", "443", "ssl/http")])
        self.assertIn("OpenSSH", rows[0].note)

    def test_paths_tls_http(self):
        evs = [
            Evidence("http_paths", "x", "ok", "", data={"results": {
                "/robots.txt": 200, "/server-status": 200, "/admin/": 401,
                "/.env": 404, "/login": 0}}),
            Evidence("tls_info", "x", "ok", "", data={
                "tls_version": "TLSv1.3", "issuer": {"organizationName": "DORY Lab"},
                "san": ["a", "b"]}),
            Evidence("web_recon", "x", "ok", "", data={
                "status_code": 200, "title": "lab", "headers": {"server": "Apache"}}),
        ]
        rows = build_surface(evs)
        kinds = [r.kind for r in rows]
        self.assertEqual(kinds, ["PATH", "PATH", "PATH", "TLS", "HTTP"])
        hot = [r for r in rows if r.hot]
        self.assertEqual([r.value for r in hot], ["/server-status"])
        self.assertEqual(next(r for r in rows if r.key == "401").note, "auth required")
        self.assertIn("SAN ×2", next(r for r in rows if r.kind == "TLS").note)

    def test_errors_and_duplicates(self):
        bad = Evidence("nmap", "x", "error", "", data={"stdout": NMAP_OUT})
        self.assertEqual(rows_from_evidence(bad), [])
        ok = Evidence("nmap", "x", "ok", "", data={"stdout": NMAP_OUT})
        self.assertEqual(len(build_surface([ok, ok])), 3)


class TestFont(unittest.TestCase):
    def test_big(self):
        rows = big("nmap_1")
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(len(r) == big_width("nmap_1") for r in rows))
        self.assertTrue(set("".join(rows)) <= set(" █▀▄"))


class TestCommandPreview(unittest.TestCase):
    def test_command_tool(self):
        t = CommandTool("nmap", "nmap", ["-F", "{target}"], "d",
                        profiles={"service": ["-sV", "{target}"]})
        self.assertEqual(t.describe_command("h"), "nmap -F h")
        self.assertEqual(t.describe_command("h", profile="service"), "nmap -sV h")
        self.assertEqual(t.describe_command("h", profile="nope"), "nmap -F h")

    def test_python_tools(self):
        from dory.tools.web_recon import WebReconTool
        from dory.tools.tls_info import TlsInfoTool
        self.assertEqual(WebReconTool().describe_command("lab"), "python · GET https://lab")
        self.assertIn("lab:443", TlsInfoTool().describe_command("https://lab/x"))


class TestAgentEvents(unittest.TestCase):
    def test_order(self):
        events = []
        tools = {"web_recon": FakeTool("web_recon", {}),
                 "nmap": FakeTool("nmap", {"stdout": NMAP_OUT})}
        with tempfile.TemporaryDirectory() as d:
            agent = Agent(DoryBrain(), tools, EvidenceStore(base_dir=d), log=lambda s: None,
                          on_event=lambda n, data: events.append(n))
            agent.run("o", "lab")
        self.assertEqual(events, ["start", "decide", "decision", "execute", "evidence",
                                  "decide", "decision", "execute", "evidence",
                                  "decide", "decision", "stop", "end"])

    def test_cancel_and_broken_listener(self):
        cancel = threading.Event()
        cancel.set()
        tools = {"web_recon": FakeTool("web_recon", {})}

        def boom(n, d):
            raise RuntimeError("display broke")
        with tempfile.TemporaryDirectory() as d:
            store = EvidenceStore(base_dir=d)
            Agent(DoryBrain(), tools, store, log=lambda s: None,
                  on_event=boom, cancel=cancel).run("o", "lab")
        self.assertEqual(store.items, [])


def _state():
    s = app.HudState("https://lab.dory.local", DoryBrain(), menu_key="2", pace=0)
    s.run_id = "20261221-000000"
    s.on_event("start", {"max_steps": 12})
    s.on_event("decide", {"step": 1})
    s.on_event("execute", {"tool": "nmap", "command": "nmap -F lab.dory.local"})
    s.add_log("[DORY] step 1: using 'nmap'")
    s.on_event("evidence", {"evidence": Evidence("nmap", "x", "ok", "s",
                                                 data={"stdout": NMAP_OUT})})
    return s


class TestRender(unittest.TestCase):
    def test_panels(self):
        for w, h in ((110, 36), (160, 46), (240, 64)):
            text = app.render(_state(), w, h, t=0.0).plain()
            lines = text.split("\n")
            self.assertEqual(len(lines), h)
            self.assertTrue(all(len(line) <= w for line in lines))
            for title in ("A G E N T   L O O P", "A C T I V E   M O D U L E",
                          "A T T A C K   S U R F A C E", "E V I D E N C E   S T O R E",
                          "TTY0", "LIVE SESSION", "lab.dory.local", "OK · EVIDENCE SAVED",
                          "ssl/http"):
                self.assertIn(title, text, (w, h, title))

    def test_phases_and_done(self):
        s = _state()
        self.assertEqual(s.phase, "evidence")
        self.assertEqual([r.key for r in s.surface], ["22", "80", "443"])
        s.on_event("stop", {"conclusion": "all good"})
        s.on_event("end", {})
        text = app.render(s, 160, 46, t=0.0).plain()
        self.assertIn("DONE", text)
        self.assertIn("run complete: all good", text)

    def test_too_small(self):
        text = app.render(_state(), 80, 24, t=0.0).plain()
        self.assertIn("needs at least", text)

    def test_counts_from_db(self):
        from dory.db import SqliteEvidenceStore
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "t.db")
            store = SqliteEvidenceStore(db_path=db, objective="o", target="lab")
            store.record("nmap", "lab", ToolResult("ok", "s"), {})
            s = app.HudState("lab", DoryBrain(), store=store)
            self.assertEqual(s.counts[:2], (1, 1))


class TestOffensiveMode(unittest.TestCase):
    """The HUD goes red only when BOTH locks are open: opt-in and scope."""

    def _render(self, optin, scope, target="https://lab.dory.local"):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "scope.txt")
            with open(path, "w") as f:
                f.write(scope)
            env = {"DORY_OFFENSIVE": optin, "DORY_SCOPE_FILE": path}
            with mock.patch.dict(os.environ, env):
                s = app.HudState(target, DoryBrain(), pace=0)
        return s, app.render(s, 110, 36, t=0.0)

    def test_red_with_both_locks(self):
        s, c = self._render("1", "dory.local\n")
        self.assertTrue(s.offensive)
        self.assertIn(" OFFENSIVE MODE ", c.plain())
        self.assertIn("authorized by scope ('dory.local')", c.plain())
        self.assertEqual(c.bg, app.OFFENSIVE_THEME[app.BG])
        used = {col for row in c.cells for _, (fg, bg, _b) in row for col in (fg, bg)}
        self.assertFalse(used & {app.BG, app.PANEL, app.BORDER, app.ACCENT, app.GREEN})

    def test_normal_if_a_lock_is_closed(self):
        for optin, scope in (("", "dory.local\n"), ("1", ""), ("1", "other.example\n")):
            s, c = self._render(optin, scope)
            self.assertFalse(s.offensive, (optin, scope))
            self.assertNotIn("OFFENSIVE", c.plain())
            self.assertIn("LIVE SESSION", c.plain())
            self.assertEqual(c.bg, app.BG)

    def test_outcomes_stay_readable(self):
        self.assertNotIn(app.OK, app.OFFENSIVE_THEME)
        self.assertNotEqual(app.OFFENSIVE_THEME[app.RED], app.OFFENSIVE_THEME[app.ACCENT])


class TestRunWithHud(unittest.TestCase):
    def test_full_run_offscreen(self):
        tools = {"web_recon": FakeTool("web_recon", {}),
                 "nmap": FakeTool("nmap", {"stdout": NMAP_OUT})}
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as d:
            store = EvidenceStore(base_dir=d)

            def factory(log, on_event, cancel):
                return Agent(DoryBrain(), tools, store, log=log,
                             on_event=on_event, cancel=cancel)
            with redirect_stdout(buf), mock.patch.dict(os.environ, {"DORY_HUD_PACE": "0"}):
                report = app.run_with_hud(factory, "lab", "o", DoryBrain(), store,
                                          sound=False, wait_enter=False)
        self.assertIn("Evidence collected: 2", report)
        out = buf.getvalue()
        self.assertIn("\033[?1049h", out)   # took the screen
        self.assertTrue(out.endswith("\033[?1049l"))  # and gave it back


class TestSound(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            paths = build_sounds(d)
            self.assertEqual(set(paths), {"boot", "decide", "execute", "found",
                                          "evidence", "error", "stop", "loop"})
            import wave
            with wave.open(paths["loop"]) as w:
                self.assertGreater(w.getnframes() / w.getframerate(), 9)

    def test_mute(self):
        with mock.patch.dict(os.environ, {"DORY_SOUND": "0"}):
            p = SoundPlayer()
        self.assertFalse(p.enabled)
        p.play("decide")       # silent, no error
        p.start_music()
        p.close()


class TestMenuHud(unittest.TestCase):
    def test_menu_uses_hud(self):
        import dory.__main__ as cli
        out = []
        answers = iter(["lab.dory.local", "y"])
        m = cli.Menu(input_fn=lambda p: next(answers), out=out.append, hud=True, sound=False)
        m.last_choice = "2"
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(cli, "DB_PATH", os.path.join(d, "t.db")), \
                mock.patch("dory.tools.catalog.default_tools",
                           return_value={"web_recon": FakeTool("web_recon", {})}), \
                mock.patch("dory.hud.run_with_hud", return_value="REPORT") as rh:
            cli._azione_regole(m)
        self.assertTrue(rh.called)
        self.assertIn("dory> 2", "\n".join(rh.call_args.kwargs["intro"]))
        self.assertIn("REPORT", out)


class TestSoundNeverBlocks(unittest.TestCase):
    """On Windows a sound call froze the whole HUD: audio must never block."""

    def _stuck_player(self):
        p = SoundPlayer(enabled=False)
        gate = threading.Event()
        p.enabled, p.music = True, True
        p.paths = {n: n for n in ("boot", "decide", "execute", "found",
                                  "evidence", "error", "stop", "loop")}
        p._backend = lambda path: gate.wait(30)      # a driver that hangs
        p._music_start_now = lambda path: gate.wait(30)
        p._worker = threading.Thread(target=p._work, daemon=True)
        p._worker.start()
        return p, gate

    def test_stuck_driver(self):
        import time
        p, gate = self._stuck_player()
        s = app.HudState("lab", DoryBrain(), sound=p, pace=0)
        t0 = time.monotonic()
        p.start_music()
        for _ in range(100):                # far more than the queue holds
            s.on_event("decide", {"step": 1})
            s.on_event("execute", {"tool": "nmap", "command": "nmap lab"})
        app.render(s, 140, 44, t=0.0)       # the screen can still take the lock
        p.close(timeout=0.2)
        self.assertLess(time.monotonic() - t0, 2.0)
        gate.set()

    def test_lock_free_while_playing(self):
        p, gate = self._stuck_player()
        s = app.HudState("lab", DoryBrain(), sound=p, pace=0)
        s.on_event("start", {"max_steps": 3})
        self.assertTrue(s.lock.acquire(timeout=0.5))
        s.lock.release()
        p.close(timeout=0.2)
        gate.set()


if __name__ == "__main__":
    unittest.main()
