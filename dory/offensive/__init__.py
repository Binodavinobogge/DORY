"""Moduli OFFENSIVI di DORY (opt-in, scope-gated, sandboxed).

Uso consentito SOLO su sistemi di cui hai l'autorizzazione.
Vedi `guard.py` per i due controlli (opt-in DORY_OFFENSIVE=1 + file di scope).
"""
from .catalog import offensive_tools
from .guard import Authorization, authorize, load_scope, offensive_enabled

__all__ = ["offensive_tools", "authorize", "Authorization",
           "load_scope", "offensive_enabled"]
