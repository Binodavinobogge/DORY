"""A tiny screen buffer for the HUD: a grid of cells, each with a style.

No dependencies: we draw into the grid, then turn it into ANSI escape codes
(24-bit color). Only the lines that changed since the last frame get
rewritten, so it stays smooth even on the Windows console.
"""
from __future__ import annotations

from typing import Optional

# a style is (foreground, background, bold); colors are "#rrggbb" or None
Style = tuple


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def sgr(style: Style) -> str:
    fg, bg, bold = style
    parts = ["0"]
    if bold:
        parts.append("1")
    if fg:
        parts.append("38;2;%d;%d;%d" % rgb(fg))
    if bg:
        parts.append("48;2;%d;%d;%d" % rgb(bg))
    return "\033[" + ";".join(parts) + "m"


class Canvas:
    def __init__(self, width: int, height: int, bg: str,
                 theme: Optional[dict[str, str]] = None):
        # theme: normal color -> color to use instead. The drawing code never
        # changes, only the paint does (see OFFENSIVE_THEME in app.py)
        self.theme = theme or {}
        bg = self.theme.get(bg, bg)
        self.w, self.h, self.bg = width, height, bg
        blank = (" ", (None, bg, False))
        self.cells = [[blank] * width for _ in range(height)]

    # ------------------------------------------------------------ drawing
    def put(self, x: int, y: int, text: str, fg: Optional[str] = None,
            bg: Optional[str] = None, bold: bool = False,
            clip: Optional[int] = None) -> int:
        """Writes text at (x, y). clip = right edge (exclusive). Returns new x."""
        if y < 0 or y >= self.h:
            return x + len(text)
        fg, bg = self.theme.get(fg, fg), self.theme.get(bg, bg)
        right = min(self.w, clip if clip is not None else self.w)
        row = self.cells[y]
        for ch in text:
            if 0 <= x < right:
                cell_bg = bg if bg is not None else row[x][1][1]
                row[x] = (ch, (fg, cell_bg, bold))
            x += 1
        return x

    def fill(self, x: int, y: int, w: int, h: int, bg: str) -> None:
        bg = self.theme.get(bg, bg)
        for yy in range(max(0, y), min(self.h, y + h)):
            for xx in range(max(0, x), min(self.w, x + w)):
                self.cells[yy][xx] = (" ", (None, bg, False))

    def hline(self, x: int, y: int, w: int, ch: str, fg: str) -> None:
        self.put(x, y, ch * max(0, w), fg)

    def vline(self, x: int, y: int, h: int, ch: str, fg: str) -> None:
        for yy in range(y, y + h):
            self.put(x, yy, ch, fg)

    # ------------------------------------------------------------ output
    def lines(self) -> list[str]:
        """Each row as an ANSI string (with its own reset at the end)."""
        out = []
        for row in self.cells:
            buf, cur = [], None
            for ch, st in row:
                if st != cur:
                    buf.append(sgr(st))
                    cur = st
                buf.append(ch)
            buf.append("\033[0m")
            out.append("".join(buf))
        return out

    def plain(self) -> str:
        """Text only, no colors (used by the tests)."""
        return "\n".join("".join(ch for ch, _ in row).rstrip() for row in self.cells)
