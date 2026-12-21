"""Catalog of OFFENSIVE tools (opt-in, sandboxed).

These tools are NOT in the normal catalog and are NOT loaded unless the user
explicitly opts in (DORY_OFFENSIVE=1) and defines an authorized scope (see
`guard.py`). Every tool runs inside the sandbox.

Deliberately CONSERVATIVE profiles: they exist to verify, on authorized systems,
whether a weakness is there - not to make more noise/damage than needed. If you
want more, add profiles, staying inside your scope.
"""
from __future__ import annotations

from ..tools.base import Tool
from . import guard
from .base import OffensiveTool


def offensive_tools(force: bool = False) -> dict[str, Tool]:
    """Returns the offensive modules ONLY if the opt-in is on.

    With force=False (default) and opt-in off, returns an empty dict: that way
    an autonomous agent doesn't even see them. force=True is for the tests.
    """
    if not force and not guard.offensive_enabled():
        return {}

    tools: list[Tool] = [
        # --- SQL injection (testing, not mass dumping) ---
        OffensiveTool(
            "sqlmap", "sqlmap",
            "SQL injection testing on a URL (sqlmap). Only on targets in scope.",
            profiles={
                # cautious detection: one technique, minimal level/risk, non-invasive
                "detect": ["-u", "{target}", "--batch", "--level=1", "--risk=1",
                           "--technique=B", "--crawl=0", "--flush-session"],
                # a bit deeper, still low risk
                "basic": ["-u", "{target}", "--batch", "--level=2", "--risk=1",
                          "--technique=BT", "--crawl=0"],
            },
            default_profile="detect", timeout=600.0),

        # --- credential brute-force (needs user-supplied lists) ---
        OffensiveTool(
            "hydra", "hydra",
            "Tries credentials against a service (hydra). Needs lists in /data "
            "(users.txt, passwords.txt) mounted in the sandbox. Authorized scope only.",
            profiles={
                # ssh with user-supplied lists, few parallel attempts
                "ssh": ["-L", "/data/users.txt", "-P", "/data/passwords.txt",
                        "-t", "4", "-f", "ssh://{target}"],
                "ftp": ["-L", "/data/users.txt", "-P", "/data/passwords.txt",
                        "-t", "4", "-f", "ftp://{target}"],
            },
            default_profile="ssh", timeout=600.0),

        # --- command injection testing (targeted) ---
        OffensiveTool(
            "commix", "commix",
            "Command injection testing on a URL (commix). Authorized scope only.",
            profiles={
                "detect": ["--url={target}", "--batch", "--level=1"],
            },
            default_profile="detect", timeout=600.0),

        # --- active template vulnerability scanner (DAST fuzzing) ---
        OffensiveTool(
            "nuclei-dast", "nuclei",
            "Active scan with fuzzing templates (nuclei -dast). More invasive "
            "than recon: authorized scope only.",
            profiles={
                "dast": ["-u", "{target}", "-dast", "-silent", "-rate-limit", "50"],
            },
            default_profile="dast", timeout=600.0),
    ]
    return {t.name: t for t in tools}
