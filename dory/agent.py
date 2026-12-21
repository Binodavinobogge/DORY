"""The AGENT: the brain + tools + evidence loop.

Each step: ask the brain for the next move (with its reasoning), run the
chosen tool, save the evidence. Stops when the brain says "stop" (with a
conclusion) or when it hits the step limit.
"""
from __future__ import annotations

from typing import Callable

from .brain.base import Brain
from .evidence import EvidenceStore
from .tools.base import Tool


class Agent:
    def __init__(self, brain: Brain, tools: dict[str, Tool],
                 store: EvidenceStore, max_steps: int = 12,
                 log: Callable[[str], None] = print):
        self.brain = brain
        self.tools = tools
        self.store = store
        self.max_steps = max_steps
        # `log` lets you redirect the output (e.g. multi-agent: one buffer per
        # agent so lines don't get mixed up). Default: print to screen.
        self.log = log

    def run(self, objective: str, target: str) -> str:
        self.log(f"[DORY] objective: {objective}")
        self.log(f"[DORY] target: {target}\n")

        for step in range(1, self.max_steps + 1):
            decision = self.brain.decide(objective, self.tools, self.store.items)

            if decision.thought:
                self.log(f"[DORY] step {step} - thinking: {decision.thought}")

            if decision.action == "stop":
                self.log(f"[DORY] step {step}: STOP - {decision.reason}")
                if decision.conclusion:
                    self.log(f"[DORY] conclusion: {decision.conclusion}")
                # if the store can save a conclusion (e.g. database), hand it over
                if hasattr(self.store, "set_conclusion"):
                    self.store.set_conclusion(decision.conclusion or decision.reason)
                break

            tool = self.tools.get(decision.tool)
            if tool is None:
                self.log(f"[DORY] step {step}: unknown tool '{decision.tool}', stopping.")
                break

            extra = f" params={decision.params}" if decision.params else ""
            self.log(f"[DORY] step {step}: using '{tool.name}'{extra} - {decision.reason}")
            result = tool.run(target, **decision.params)
            ev = self.store.record(tool.name, target, result, decision.params)
            self.log(f"        -> {ev.status}: {result.summary}")

        return self.store.report()
