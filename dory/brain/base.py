"""The shape every brain shares (fake, rule-based or a real LLM).

A brain gets: the objective, the tool menu, the evidence collected so far.
It answers with ONE decision: which tool to use (with which params), or stop.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Decision:
    """What the brain wants to do next."""

    action: str                 # "use_tool" or "stop"
    tool: str | None = None     # which tool (when use_tool)
    params: dict[str, Any] = field(default_factory=dict)  # params for the tool
    reason: str = ""            # short reason
    thought: str = ""           # the brain's longer reasoning (ReAct)
    conclusion: str = ""        # final conclusion, when action == "stop"


class Brain:
    """Base class: every concrete brain inherits from this."""

    max_steps: int = 12     # how many steps a run gets, unless the agent says otherwise

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        raise NotImplementedError
