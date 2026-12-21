"""Banner DORY prints when it starts in a terminal.

    from dory.banner import show_banner
    show_banner()                 # full banner
    show_banner(subtitle="LLM agent")

Turn it off with DORY_NO_BANNER=1. Colors turn off on their own if the output
isn't a terminal, or with NO_COLOR=1 (https://no-color.org).
If the terminal can't handle Unicode characters (old Windows consoles on
cp1252) it uses an all-ASCII version instead of erroring out.
"""
from __future__ import annotations

import os
import sys
from typing import Optional, TextIO

from . import __version__

# same colors as the README: cyan 00ffd5, green 39ff14, red ff0033
CYAN = "\033[38;2;0;255;213m"
GREEN = "\033[38;2;57;255;20m"
RED = "\033[38;2;255;0;51m"
DIM = "\033[2m"
RESET = "\033[0m"

_LOGO = [
    "██████╗  ██████╗ ██████╗ ██╗   ██╗",
    "██╔══██╗██╔═══██╗██╔══██╗╚██╗ ██╔╝",
    "██║  ██║██║   ██║██████╔╝ ╚████╔╝ ",
    "██║  ██║██║   ██║██╔══██╗  ╚██╔╝  ",
    "██████╔╝╚██████╔╝██║  ██║   ██║   ",
    "╚═════╝  ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ",
]

_LOGO_ASCII = [
    " ____    ___   ____  __   __",
    "|  _ \\  / _ \\ |  _ \\ \\ \\ / /",
    "| | | || | | || |_) | \\ V / ",
    "| |_| || |_| ||  _ <   | |  ",
    "|____/  \\___/ |_| \\_\\  |_|  ",
    "                            ",
]

# generic little fish, hand-drawn (no character)
_FISH = [
    "             o    ",
    "   |\\    .-'''-. o ",
    "   | \\  /  )))  \\  ",
    "   |  >|  )))  o >",
    "   | /  \\  )))  /  ",
    "   |/    '-...-'   ",
]

_TAGLINE = "[ LLM-driven penetration testing framework ]"
_WARNING = "[!] only on systems you own or are authorized to test"


def _enable_windows_ansi() -> bool:
    """Turns on ANSI sequences on the Windows 10+ console."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def _use_color(stream: TextIO) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if os.name == "nt":
        return _enable_windows_ansi()
    return os.environ.get("TERM") != "dumb"


def _can_encode(text: str, stream: TextIO) -> bool:
    enc = getattr(stream, "encoding", None)
    if not enc:  # es. StringIO: tiene testo, nessuna codifica da rispettare
        return True
    try:
        text.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def render(subtitle: Optional[str] = None, color: bool = False,
           unicode: bool = True) -> str:
    """Builds the banner as a string (handy in tests too)."""
    logo = _LOGO if unicode else _LOGO_ASCII
    width = max(len(line) for line in logo)

    def paint(code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    lines = [""]
    for left, right in zip(logo, _FISH):
        lines.append("  " + paint(CYAN, left.ljust(width)) + "  " + paint(GREEN, right))
    lines.append("")
    lines.append("  " + paint(GREEN, _TAGLINE))
    info = f"v{__version__}"
    if subtitle:
        info += f"  ::  {subtitle}"
    lines.append("  " + paint(DIM, info) + "   " + paint(RED, _WARNING))
    lines.append("")
    return "\n".join(line.rstrip() for line in lines)


def show_banner(subtitle: Optional[str] = None,
                stream: Optional[TextIO] = None) -> None:
    """Prints the banner, unless it was disabled with DORY_NO_BANNER."""
    if os.environ.get("DORY_NO_BANNER", "").strip() not in ("", "0"):
        return
    out = stream if stream is not None else sys.stdout
    unicode = _can_encode(render(subtitle), out)
    text = render(subtitle, color=_use_color(out), unicode=unicode)
    try:
        print(text, file=out)
    except (UnicodeEncodeError, OSError):
        pass  # the banner must never block DORY


if __name__ == "__main__":
    show_banner()
