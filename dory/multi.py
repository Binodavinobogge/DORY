"""MULTI-AGENT: several agents working in parallel.

A single agent looks at one target at a time. When there are many targets
(a list of hosts, several subdomains...) it pays to run them together.

`MultiAgent` launches N agents in parallel (threads: the work is almost all
waiting on the network and external processes, so threads are plenty).
Each agent has:
  - its own brain (built by `brain_factory`, so they don't share state);
  - its own store/run (built by `store_factory`): using the SAME SQLite
    database is fine, each run is separate and the DB is in WAL mode.

In the end it gathers one result per target, in the order they started.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Callable

from .agent import Agent
from .brain.base import Brain
from .tools.base import Tool


@dataclass
class AgentJob:
    """A job: one objective against one target."""

    target: str
    objective: str = "Reconnaissance of the target"


@dataclass
class JobResult:
    """Outcome of an agent's work on one target."""

    target: str
    objective: str
    run_id: str
    report: str = ""
    log: str = ""
    error: str | None = None


class MultiAgent:
    def __init__(self,
                 brain_factory: Callable[[], Brain],
                 tools: dict[str, Tool],
                 store_factory: Callable[[AgentJob], object],
                 max_steps: int | None = None,
                 max_workers: int = 4):
        self.brain_factory = brain_factory
        self.tools = tools
        self.store_factory = store_factory
        self.max_steps = max_steps
        self.max_workers = max_workers
        self._cancel = threading.Event()

    def _one(self, job: AgentJob) -> JobResult:
        lines: list[str] = []
        store = self.store_factory(job)
        run_id = getattr(store, "run_id", "")
        try:
            agent = Agent(self.brain_factory(), self.tools, store,
                          max_steps=self.max_steps, log=lines.append,
                          cancel=self._cancel)
            report = agent.run(job.objective, job.target)
            return JobResult(target=job.target, objective=job.objective,
                             run_id=run_id, report=report, log="\n".join(lines))
        except Exception as e:  # one agent crashing must not stop the others
            return JobResult(target=job.target, objective=job.objective,
                             run_id=run_id, log="\n".join(lines),
                             error=f"{type(e).__name__}: {e}")

    def run(self, jobs: list[AgentJob],
            on_done: Callable[[JobResult], None] | None = None) -> list[JobResult]:
        """Runs all jobs in parallel. Returns the results in job order.

        `on_done` (optional) is called as soon as an agent finishes, handy for
        printing progress while the others are still working.
        """
        results: dict[int, JobResult] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            futures = {ex.submit(self._one, job): i for i, job in enumerate(jobs)}
            try:
                for fut in as_completed(futures):
                    idx = futures[fut]
                    res = fut.result()
                    results[idx] = res
                    if on_done:
                        on_done(res)
            except KeyboardInterrupt:  # stop everybody, leave nothing running
                self._cancel.set()
                for fut in futures:
                    fut.cancel()
                for tool in self.tools.values():
                    tool.interrupt()
                raise
        return [results[i] for i in range(len(jobs))]
