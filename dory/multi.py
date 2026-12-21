"""MULTI-AGENTE: piu' agenti che lavorano in parallelo.

Un singolo agente esamina un bersaglio alla volta. Quando i bersagli sono tanti
(una lista di host, piu' sottodomini...) conviene farli lavorare insieme.

`MultiAgent` lancia N agenti in parallelo (thread: il lavoro e' quasi tutto
attesa di rete e di processi esterni, quindi i thread bastano e avanzano).
Ogni agente ha:
  - il suo cervello (creato da `brain_factory`, cosi' non condividono stato);
  - il suo store/run (creato da `store_factory`): se usano lo STESSO database
    SQLite va bene, ogni run e' separata e il DB e' in modalita' WAL.

Alla fine raccoglie un risultato per bersaglio, nell'ordine di partenza.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Callable

from .agent import Agent
from .brain.base import Brain
from .tools.base import Tool


@dataclass
class AgentJob:
    """Un compito: un obiettivo su un bersaglio."""

    target: str
    objective: str = "Ricognizione del bersaglio"


@dataclass
class JobResult:
    """Esito del lavoro di un agente su un bersaglio."""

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
                 max_steps: int = 12,
                 max_workers: int = 4):
        self.brain_factory = brain_factory
        self.tools = tools
        self.store_factory = store_factory
        self.max_steps = max_steps
        self.max_workers = max_workers

    def _one(self, job: AgentJob) -> JobResult:
        lines: list[str] = []
        store = self.store_factory(job)
        run_id = getattr(store, "run_id", "")
        try:
            agent = Agent(self.brain_factory(), self.tools, store,
                          max_steps=self.max_steps, log=lines.append)
            report = agent.run(job.objective, job.target)
            return JobResult(target=job.target, objective=job.objective,
                             run_id=run_id, report=report, log="\n".join(lines))
        except Exception as e:  # un agente che cade non deve fermare gli altri
            return JobResult(target=job.target, objective=job.objective,
                             run_id=run_id, log="\n".join(lines),
                             error=f"{type(e).__name__}: {e}")

    def run(self, jobs: list[AgentJob],
            on_done: Callable[[JobResult], None] | None = None) -> list[JobResult]:
        """Esegue tutti i job in parallelo. Ritorna i risultati in ordine di job.

        `on_done` (facoltativo) viene chiamato appena un agente finisce, utile per
        stampare l'avanzamento mentre gli altri lavorano ancora.
        """
        results: dict[int, JobResult] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            futures = {ex.submit(self._one, job): i for i, job in enumerate(jobs)}
            for fut in as_completed(futures):
                idx = futures[fut]
                res = fut.result()
                results[idx] = res
                if on_done:
                    on_done(res)
        return [results[i] for i in range(len(jobs))]
