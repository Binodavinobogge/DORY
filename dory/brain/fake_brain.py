"""FAKE brain (offline): no LLM, no API key.

Same shape as a real brain, but with one simple rule we wrote ourselves:
try every available tool once, then stop. It lets you run and understand the
agent LOOP without depending on anything. Swap it for an LLM brain later:
only this class changes.
"""
from __future__ import annotations

from .base import Brain, Decision


class FakeBrain(Brain):
    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        # which tools did I already use? (read them from the evidence)
        already_used = {ev.tool for ev in evidence}

        # first available tool I haven't used yet -> use it
        for tool_name in tools:
            if tool_name not in already_used:
                return Decision(
                    action="use_tool",
                    tool=tool_name,
                    reason=f"Haven't tried '{tool_name}' yet, using it for the objective.",
                )

        # used everything -> done
        return Decision(
            action="stop",
            reason="Used every available tool.",
        )
