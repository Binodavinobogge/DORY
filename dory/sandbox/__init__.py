"""DORY's sandbox: run commands with as few privileges as possible.

ARTEX isolates every tool (landlock/containers). We do something similar but
PORTABLE: `run_sandboxed()` picks the best isolation available on the machine
and always tells you WHICH level it used (no fake security).

Isolation levels (strongest to weakest):
  1. bubblewrap (`bwrap`)  - namespaces: read-only filesystem, throwaway /tmp,
     network can be turned off. This is real isolation.
  2. firejail               - profile-based sandbox, network can be turned off.
  3. rlimit (fallback)      - no namespaces: we cap CPU, memory, number of
     processes and file size (`resource` module, Unix only), plus a cleaned
     environment and a separate session. Better than nothing, but it does NOT
     isolate the network.

If none of them exists (plain Windows) the backend is "none", and the offensive
tools refuse to start.

OFFENSIVE tools (brute-force, injection) must ALWAYS go through here.
"""
from .runner import (
    SandboxConfig,
    SandboxResult,
    available_backend,
    describe_backend,
    run_sandboxed,
)

__all__ = [
    "SandboxConfig", "SandboxResult", "available_backend",
    "describe_backend", "run_sandboxed",
]
