"""Catalog of OFFENSIVE tools (opt-in, sandboxed).

These tools are NOT in the normal catalog and are NOT loaded unless the user
explicitly opts in (DORY_OFFENSIVE=1) and defines an authorized scope (see
`guard.py`). Every tool runs inside the sandbox.

Deliberately CONSERVATIVE profiles: they exist to verify, on authorized systems,
whether a weakness is there - not to make more noise/damage than needed. If you
want more, add profiles, staying inside your scope.
"""
from __future__ import annotations

from typing import Type

from ..tools.base import Tool
from . import guard
from .base import DockerOffensiveTool, OffensiveTool


def _build(cls: Type[OffensiveTool]) -> list[OffensiveTool]:
    """The offensive modules, built from `cls` (local sandbox OR Docker)."""
    return [
        # --- SQL injection (testing, not mass dumping) ---
        cls(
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
        cls(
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
        cls(
            "commix", "commix",
            "Command injection testing on a URL (commix). Authorized scope only.",
            profiles={
                "detect": ["--url={target}", "--batch", "--level=1"],
            },
            default_profile="detect", timeout=600.0),

        # --- active template vulnerability scanner (DAST fuzzing) ---
        cls(
            "nuclei-dast", "nuclei",
            "Active scan with fuzzing templates (nuclei -dast). More invasive "
            "than recon: authorized scope only.",
            profiles={
                "dast": ["-u", "{target}", "-dast", "-silent", "-rate-limit", "50"],
            },
            default_profile="dast", timeout=600.0),
    ]


def offensive_tools(force: bool = False) -> dict[str, Tool]:
    """The offensive modules that run in the LOCAL sandbox (bubblewrap/firejail).

    Returns them ONLY if the opt-in is on; with opt-in off an autonomous agent
    doesn't even see them (empty dict). force=True is for the tests.
    """
    if not force and not guard.offensive_enabled():
        return {}
    return {t.name: t for t in _build(OffensiveTool)}


def docker_offensive_tools(force: bool = False) -> dict[str, Tool]:
    """The same offensive modules, but each one runs INSIDE the
    Dockerfile.offensive container (DORY starts it on confirmation). Same opt-in
    rule as above."""
    if not force and not guard.offensive_enabled():
        return {}
    return {t.name: t for t in _build(DockerOffensiveTool)}
