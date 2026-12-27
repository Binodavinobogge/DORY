"""DORY's live HUD (terminal interface): see app.py.

    python -m dory.hud <target> [--brain rules|fake|llm] [--mute] [--no-music]
"""
from .app import HudState, hud_supported, render, run_with_hud

__all__ = ["HudState", "hud_supported", "render", "run_with_hud"]
