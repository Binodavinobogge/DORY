"""DORY's OFFENSIVE modules (opt-in, scope-gated, sandboxed).

Use them ONLY on systems you are authorized to test.
See `guard.py` for the two checks (opt-in DORY_OFFENSIVE=1 + scope file).
"""
from .catalog import docker_offensive_tools, offensive_tools
from .guard import (
    Authorization,
    authorize,
    authorize_session,
    clear_session_scope,
    load_scope,
    offensive_enabled,
    session_scope,
)

__all__ = ["offensive_tools", "docker_offensive_tools", "authorize",
           "Authorization", "load_scope", "offensive_enabled",
           "authorize_session", "clear_session_scope", "session_scope"]
