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

        # --- active scan with CVE / known-exploited templates ---
        cls(
            "nuclei-cve", "nuclei",
            "Active scan with CVE / known-exploited templates (nuclei). More "
            "aggressive than nuclei-dast: authorized scope only.",
            profiles={
                "cve": ["-u", "{target}", "-tags", "cve,known-exploited",
                        "-silent", "-rate-limit", "50"],
            },
            default_profile="cve", timeout=900.0),

        # --- XSS (cross-site scripting) testing ---
        cls(
            "dalfox", "dalfox",
            "XSS testing on a URL (dalfox). Authorized scope only.",
            profiles={
                "detect": ["url", "{target}", "--silence", "--no-color",
                           "--skip-bav", "--worker", "10"],
            },
            default_profile="detect", timeout=600.0),

        # --- server-side template injection (SSTI) testing ---
        cls(
            "sstimap", "sstimap",
            "Server-side template injection testing (SSTImap). Authorized scope only.",
            profiles={
                "detect": ["-u", "{target}"],
            },
            default_profile="detect", timeout=600.0),

        # --- SQL injection (fast, modern sqlmap alternative) ---
        cls(
            "ghauri", "ghauri",
            "Fast SQL injection testing on a URL (ghauri). Authorized scope only.",
            profiles={
                "detect": ["-u", "{target}", "--batch", "--level", "1"],
            },
            default_profile="detect", timeout=600.0),

        # --- CRLF injection testing ---
        cls(
            "crlfuzz", "crlfuzz",
            "CRLF injection testing on a URL (crlfuzz). Authorized scope only.",
            profiles={
                "detect": ["-u", "{target}", "-s"],
            },
            default_profile="detect", timeout=600.0),

        # --- active web fuzzing (needs your wordlist in /data) ---
        cls(
            "wfuzz", "wfuzz",
            "Active web fuzzing on a URL (wfuzz). Needs a wordlist in /data "
            "(wordlist.txt) mounted in the sandbox. Authorized scope only.",
            profiles={
                "paths": ["-w", "/data/wordlist.txt", "--hc", "404", "{target}/FUZZ"],
            },
            default_profile="paths", timeout=600.0),

        # --- CMS exploitation scan (WordPress / Joomla / Drupal) ---
        cls(
            "cmsmap", "cmsmap",
            "CMS exploitation scan for WordPress/Joomla/Drupal (CMSmap). "
            "Authorized scope only.",
            profiles={
                "scan": ["{target}", "-f", "W,J,D", "--noedb"],
            },
            default_profile="scan", timeout=900.0),

        # --- credential brute-force on many services (needs lists in /data) ---
        cls(
            "medusa", "medusa",
            "Credential brute-force on a service (medusa). Needs lists in /data "
            "(users.txt, passwords.txt). Authorized scope only.",
            profiles={
                "ssh": ["-h", "{target}", "-U", "/data/users.txt",
                        "-P", "/data/passwords.txt", "-M", "ssh", "-t", "4", "-f"],
                "ftp": ["-h", "{target}", "-U", "/data/users.txt",
                        "-P", "/data/passwords.txt", "-M", "ftp", "-t", "4", "-f"],
            },
            default_profile="ssh", timeout=600.0),

        # --- flexible credential brute-force (needs lists in /data) ---
        cls(
            "patator", "patator",
            "Flexible credential brute-force (patator). Needs lists in /data "
            "(users.txt, passwords.txt). Authorized scope only.",
            profiles={
                "ssh": ["ssh_login", "host={target}", "user=FILE0",
                        "password=FILE1", "0=/data/users.txt",
                        "1=/data/passwords.txt",
                        "-x", "ignore:mesg=Authentication failed."],
            },
            default_profile="ssh", timeout=600.0),

        # --- SMB / WinRM credential spray (needs lists in /data) ---
        cls(
            "nxc", "nxc",
            "SMB/WinRM credential spray and checks (NetExec, the crackmapexec "
            "successor). Needs lists in /data (users.txt, passwords.txt). "
            "Authorized scope only.",
            profiles={
                "smb": ["smb", "{target}", "-u", "/data/users.txt",
                        "-p", "/data/passwords.txt"],
                "winrm": ["winrm", "{target}", "-u", "/data/users.txt",
                          "-p", "/data/passwords.txt"],
            },
            default_profile="smb", timeout=600.0),

        # --- JWT token attacks (APIs) ---
        cls(
            "jwt_tool", "jwt_tool",
            "JWT token attacks for APIs (jwt_tool). Needs a token/cookie supplied "
            "via its options. Authorized scope only.",
            profiles={
                "scan": ["-t", "{target}", "-M", "at"],
            },
            default_profile="scan", timeout=300.0),

        # --- subdomain takeover check ---
        cls(
            "subzy", "subzy",
            "Subdomain takeover check on a host (subzy). Authorized scope only.",
            profiles={
                "run": ["run", "--target", "{target}"],
            },
            default_profile="run", timeout=300.0),

        # --- recover source from an exposed .git directory ---
        cls(
            "git-dumper", "git-dumper",
            "Downloads an exposed .git directory to recover source (git-dumper). "
            "Authorized scope only.",
            profiles={
                "dump": ["{target}/.git", "/tmp/dory-gitdump"],
            },
            default_profile="dump", timeout=600.0),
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
