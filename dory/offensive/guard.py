"""The "guard" for the offensive modules.

Offensive modules (brute-force, injection) can do damage and are only
legitimate on systems you have WRITTEN authorization for. That's why they never
start on their own: they must pass TWO checks, both in the CODE (not the prompt).

1. Explicit OPT-IN: the DORY_OFFENSIVE environment variable must be "1".
   Without it, the offensive modules aren't even loaded into the catalog.

2. SCOPE (authorized scope): the target must appear in a scope file
   (DORY_SCOPE_FILE, default `dory-scope.txt`): one line per authorized host or
   domain. If the target isn't listed, the tool REFUSES to run. This mirrors the
   golden rule of pentesting: don't touch anything outside the agreed scope.

This file is NOT meant to bypass controls: it exists to enforce one.
"""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from urllib.parse import urlparse


def offensive_enabled() -> bool:
    """True only if the user explicitly opted in."""
    return os.environ.get("DORY_OFFENSIVE", "").strip() in {"1", "true", "yes", "on"}


def scope_file_path() -> str:
    return os.environ.get("DORY_SCOPE_FILE", "dory-scope.txt")


def _host_of(target: str) -> str:
    """Extracts the bare host from a target (url, host:port, host)."""
    t = (target or "").strip()
    if "://" in t:
        t = urlparse(t).hostname or ""
    else:
        t = t.split("/")[0]
        # drop the port but do not break bracketed IPv6
        if t.count(":") == 1 and "]" not in t:
            t = t.split(":")[0]
    return t.strip("[]").lower()


def load_scope(path: str | None = None) -> list[str]:
    """Reads the scope entries (ignores blank lines and # comments)."""
    path = path or scope_file_path()
    if not os.path.exists(path):
        return []
    entries: list[str] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip().lower()
            if line:
                entries.append(line)
    return entries


def _match(host: str, entry: str) -> bool:
    """does host fall within the scope entry?

    - exact match (host or IP);
    - subdomain: host ends with '.' + domain (e.g. api.example.com in example.com);
    - CIDR network: the host's IP inside the range (e.g. 10.0.0.0/24).
    """
    if host == entry:
        return True
    if host.endswith("." + entry):
        return True
    if "/" in entry:  # possibly a CIDR
        try:
            net = ipaddress.ip_network(entry, strict=False)
            return ipaddress.ip_address(host) in net
        except ValueError:
            return False
    return False


@dataclass
class Authorization:
    allowed: bool
    reason: str


def authorize(target: str, scope_path: str | None = None) -> Authorization:
    """Decides whether a target is authorized for the offensive modules."""
    if not offensive_enabled():
        return Authorization(False,
            "offensive modules are off (set DORY_OFFENSIVE=1 to enable them, "
            "only on authorized systems)")
    host = _host_of(target)
    if not host:
        return Authorization(False, f"invalid target: '{target}'")
    scope = load_scope(scope_path)
    if not scope:
        return Authorization(False,
            f"no authorized scope: create '{scope_file_path()}' with the hosts "
            "you are authorized for (one line per host/domain/CIDR)")
    for entry in scope:
        if _match(host, entry):
            return Authorization(True, f"'{host}' authorized by scope ('{entry}')")
    return Authorization(False,
        f"'{host}' is NOT in the authorized scope ({scope_file_path()}): refusing")
