"""Test del banner: niente colori fuori dal terminale, fallback ASCII, spegnimento."""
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
    def test_render_contiene_versione_e_avviso(self):
        txt = render(subtitle="prova")
        self.assertIn(f"v{__version__}", txt)
        self.assertIn("prova", txt)
        self.assertIn("autorizzati", txt)
        self.assertNotIn("\033[", txt)

    def test_versione_ascii_e_davvero_ascii(self):
        render(unicode=False).encode("ascii")

    def test_stream_non_terminale_niente_colori(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": ""}):
            show_banner(stream=buf)
        self.assertIn("██", buf.getvalue())
        self.assertNotIn("\033[", buf.getvalue())

    def test_console_cp1252_usa_ascii(self):
        raw = io.BytesIO()
        buf = io.TextIOWrapper(raw, encoding="cp1252")
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": ""}):
            show_banner(stream=buf)
        buf.flush()
        self.assertIn(b"|____/", raw.getvalue())

    def test_si_spegne(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"DORY_NO_BANNER": "1"}):
            show_banner(stream=buf)
        self.assertEqual(buf.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
