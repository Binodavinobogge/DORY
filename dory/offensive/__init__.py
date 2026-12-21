"""DORY's OFFENSIVE modules (opt-in, scope-gated, sandboxed).

Use them ONLY on systems you are authorized to test.
See `guard.py` for the two checks (opt-in DORY_OFFENSIVE=1 + scope file).
"""
from .catalog import offensive_tools
from .guard import Authorization, authorize, load_scope, offensive_enabled

__all__ = ["offensive_tools", "authorize", "Authorization",
           "load_scope", "offensive_enabled"]
