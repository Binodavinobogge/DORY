"""The AGENT: the brain + tools + evidence loop.

Each step: ask the brain for the next move (with its reasoning), run the
chosen tool, save the evidence. Stops when the brain says "stop" (with a
conclusion) or when it hits the step limit.
"""
from __future__ import annotations

import threading
from typing import Any, Callable, Optional

from .brain.base import Brain
from .evidence import EvidenceStore
from .tools.base import Tool, ToolResult


class Agent:
    def __init__(self, brain: Brain, tools: dict[str, Tool],
                 store: EvidenceStore, max_steps: Optional[int] = None,
                 log: Callable[[str], None] = print,
                 on_event: Optional[Callable[[str, dict[str, Any]], None]] = None,
                 cancel: Optional[threading.Event] = None):
        self.brain = brain
        self.tools = tools
        self.store = store
        self.max_steps = max_steps or getattr(brain, "max_steps", 12)
        # `log` lets you redirect the output (e.g. multi-agent: one buffer per
        # agent so lines don't get mixed up). Default: print to screen.
        self.log = log
        # `on_event` gets every phase of the loop as (name, data): the HUD uses
        # it to light up DECIDE / EXECUTE / EVIDENCE live. Events:
        #   start, decide, decision, execute, evidence, stop, end
        self.on_event = on_event
        # set this from another thread to stop cleanly before the next step
        self.cancel = cancel if cancel is not None else threading.Event()
        self._current: Optional[Tool] = None

    def _emit(self, name: str, **data: Any) -> None:
        if self.on_event is not None:
            try:
                self.on_event(name, data)
            except Exception:
                pass  # a broken display must never break the run

    def interrupt(self) -> None:
        """Stops the run now, killing the tool that is working."""
        self.cancel.set()
        tool = self._current
        if tool is not None:
            tool.interrupt()

    @staticmethod
    def _describe(tool: Tool, target: str, params: dict[str, Any]) -> str:
        try:
            return tool.describe_command(target, **params)
        except Exception:
            return tool.name

    def _use(self, tool: Tool, target: str, params: dict[str, Any]) -> ToolResult:
        """Runs a tool. If it blows up that's one failed step, not the end."""
        self._current = tool
        try:
            return tool.run(target, **params)
        except Exception as e:
            return ToolResult(status="error", summary=f"{tool.name}: unexpected error",
                              error=f"{type(e).__name__}: {e}")
        finally:
            self._current = None

    def run(self, objective: str, target: str) -> str:
        self.log(f"[DORY] objective: {objective}")
        self.log(f"[DORY] target: {target}\n")
        self._emit("start", objective=objective, target=target, max_steps=self.max_steps)

        for step in range(1, self.max_steps + 1):
            if self.cancel.is_set():
                self.log(f"[DORY] step {step}: cancelled.")
                self._emit("stop", step=step, reason="cancelled", conclusion="")
                break
            self._emit("decide", step=step)
            decision = self.brain.decide(objective, self.tools, self.store.items)
            self._emit("decision", step=step, decision=decision)

            if decision.thought:
                self.log(f"[DORY] step {step} - thinking: {decision.thought}")

            if decision.action == "stop":
                self.log(f"[DORY] step {step}: STOP - {decision.reason}")
                if decision.conclusion:
                    self.log(f"[DORY] conclusion: {decision.conclusion}")
                # if the store can save a conclusion (e.g. database), hand it over
                if hasattr(self.store, "set_conclusion"):
                    self.store.set_conclusion(decision.conclusion or decision.reason)
                self._emit("stop", step=step, reason=decision.reason,
                           conclusion=decision.conclusion)
                break

            tool = self.tools.get(decision.tool)
            if tool is None:
                self.log(f"[DORY] step {step}: unknown tool '{decision.tool}', stopping.")
                self._emit("stop", step=step, reason=f"unknown tool {decision.tool}",
                           conclusion="")
                break

            extra = f" params={decision.params}" if decision.params else ""
            self.log(f"[DORY] step {step}: using '{tool.name}'{extra} - {decision.reason}")
            self._emit("execute", step=step, tool=tool.name, params=decision.params,
                       command=self._describe(tool, target, decision.params))
            result = self._use(tool, target, decision.params)
            ev = self.store.record(tool.name, target, result, decision.params)
            self.log(f"        -> {ev.status}: {result.summary}")
            self._emit("evidence", step=step, evidence=ev)

        report = self.store.report()
        self._emit("end", report=report)
        return report
