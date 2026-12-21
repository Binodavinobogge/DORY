"""Banner tests: no colors outside a terminal, ASCII fallback, switch-off."""
from __future__ import annotations

import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory import __version__
from dory.banner import render, show_banner


class BannerTest(unittest.TestCase):
    def test_render_contains_version_and_warning(self):
        txt = render(subtitle="demo")
        self.assertIn(f"v{__version__}", txt)
        self.assertIn("demo", txt)
        self.assertIn("authorized", txt)
        self.assertNotIn("\033[", txt)

    def test_ascii_version_is_really_ascii(self):
        render(unicode=False).encode("ascii")

    def test_non_terminal_stream_no_colors(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": ""}):
            show_banner(stream=buf)
        self.assertIn("██", buf.getvalue())
        self.assertNotIn("\033[", buf.getvalue())

    def test_cp1252_console_uses_ascii(self):
        raw = io.BytesIO()
        buf = io.TextIOWrapper(raw, encoding="cp1252")
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": ""}):
            show_banner(stream=buf)
        buf.flush()
        self.assertIn(b"|____/", raw.getvalue())

    def test_switch_off(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": "1"}):
            show_banner(stream=buf)
        self.assertEqual(buf.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
