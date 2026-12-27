"""Tests for the interactive menu of python -m dory."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dory.__main__ as cli
from dory.tools.base import ToolResult


def fake_menu(*answers):
    """A menu that reads answers from a list and writes to a list."""
    it = iter(answers)
    out: list[str] = []

    def _input(prompt):
        out.append(prompt)
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    return cli.Menu(input_fn=_input, out=out.append), out


class TargetTest(unittest.TestCase):
    def test_valid_targets(self):
        for t in ("scanme.nmap.org", "127.0.0.1", "https://example.com/a?b=1", "[::1]:8080"):
            self.assertTrue(cli.valid_target(t), t)

    def test_invalid_targets(self):
        for t in ("", "   ", "ciao mondo", "a;rm -rf", "$(id)", "a|b", "...", "x" * 400):
            self.assertFalse(cli.valid_target(t), t)


class MenuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "dory.db")
        patcher = mock.patch.object(cli, "DB_PATH", self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_invalid_choice_does_not_crash(self):
        m, out = fake_menu()
        m.run_once("42")
        self.assertTrue(any("not a valid choice" in s for s in out))

    def test_zero_and_q_exit(self):
        for scelta in ("0", "q", "esci"):
            m, _ = fake_menu()
            with self.assertRaises(cli._Esci):
                m.run_once(scelta)

    def test_ctrl_d_closes_the_loop(self):
        m, _ = fake_menu()  # no answer -> EOFError at the first prompt
        with self.assertRaises(cli._Esci):
            m.loop()

    def test_no_confirmation_runs_nothing(self):
        m, out = fake_menu("example.com", "n")
        with mock.patch("dory.tools.web_recon.WebReconTool.run") as run:
            m.run_once("1")
        run.assert_not_called()
        self.assertFalse(os.path.exists(self.db))

    def test_bad_target_three_times_returns_to_menu(self):
        m, out = fake_menu("a b", "a;b", "$(x)")
        with mock.patch("dory.tools.web_recon.WebReconTool.run") as run:
            m.run_once("1")
        run.assert_not_called()
        self.assertTrue(any("too many attempts" in s for s in out))

    def test_agent_saves_to_db_and_makes_report(self):
        from dory.tools.web_recon import WebReconTool
        only = {"web_recon": WebReconTool()}  # rule brain: web_recon then stop
        finto = ToolResult(status="ok", summary="HTTP 200, nginx", data={})
        m, out = fake_menu("example.com", "y")
        with mock.patch("dory.tools.catalog.default_tools", return_value=only), \
                mock.patch("dory.tools.web_recon.WebReconTool.run", return_value=finto) as run:
            m.run_once("1")  # option 1 = rule-based agent
        run.assert_called_once()
        self.assertTrue(os.path.exists(self.db))

        from dory.db import list_runs
        runs = list_runs(self.db)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["n_evidence"], 1)

        cwd = os.getcwd()
        os.chdir(self.tmp.name)
        try:
            m2, out2 = fake_menu()
            m2.run_once("6")  # option 6 = last run report
            self.assertTrue(any(f.startswith("report-") for f in os.listdir(".")))
        finally:
            os.chdir(cwd)

    def test_a_broken_action_does_not_close_dory(self):
        m, out = fake_menu()
        with mock.patch.object(m.voci[4], "action", side_effect=RuntimeError("boom")):
            m.run_once("5")
        self.assertTrue(any("boom" in s for s in out))

    def test_ctrl_c_in_an_action_returns_to_menu(self):
        m, out = fake_menu()
        with mock.patch.object(m.voci[4], "action", side_effect=KeyboardInterrupt):
            m.run_once("5")
        self.assertTrue(any("back to the menu" in s for s in out))

    def test_ascii_menu_for_old_consoles(self):
        m, out = fake_menu()
        m.unicode = False
        m.show()
        "\n".join(out).encode("ascii")

    def test_report_without_db(self):
        m, out = fake_menu()
        m.run_once("6")
        self.assertTrue(any("no " in s for s in out))


class NonInterattivoTest(unittest.TestCase):
    def test_outside_a_terminal_prints_only_commands(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": "1"}), \
                mock.patch.object(sys, "stdin", io.StringIO("1\n")), redirect_stdout(buf):
            rc = cli.main([])
        self.assertEqual(rc, 0)
        self.assertIn("useful commands", buf.getvalue())
        self.assertNotIn("dory>", buf.getvalue())

    def test_dory_no_menu(self):
        with mock.patch.dict(os.environ, {"DORY_NO_MENU": "1"}):
            self.assertFalse(cli.interactive_allowed())


if __name__ == "__main__":
    unittest.main()
