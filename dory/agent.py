"""L'AGENTE: il ciclo cervello + strumenti + prove.

Ad ogni passo: chiede al cervello il prossimo passo (con il suo ragionamento),
esegue lo strumento scelto, salva la prova. Si ferma quando il cervello dice
"stop" (con una conclusione) o al limite di passi.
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
        # `log` permette di dirottare l'output (es. multi-agente: un buffer per
        # agente, cosi' le righe non si mescolano). Default: stampa a schermo.
        self.log = log

    def run(self, objective: str, target: str) -> str:
        self.log(f"[DORY] obiettivo: {objective}")
        self.log(f"[DORY] bersaglio: {target}\n")

        for passo in range(1, self.max_steps + 1):
            decision = self.brain.decide(objective, self.tools, self.store.items)

            if decision.thought:
                self.log(f"[DORY] passo {passo} - ragiono: {decision.thought}")

            if decision.action == "stop":
                self.log(f"[DORY] passo {passo}: STOP - {decision.reason}")
                if decision.conclusion:
                    self.log(f"[DORY] conclusione: {decision.conclusion}")
                # se lo store sa salvare una conclusione (es. database), gliela diamo
                if hasattr(self.store, "set_conclusion"):
                    self.store.set_conclusion(decision.conclusion or decision.reason)
                break

            tool = self.tools.get(decision.tool)
            if tool is None:
                self.log(f"[DORY] passo {passo}: strumento sconosciuto '{decision.tool}', mi fermo.")
                break

            extra = f" params={decision.params}" if decision.params else ""
            self.log(f"[DORY] passo {passo}: uso '{tool.name}'{extra} - {decision.reason}")
            result = tool.run(target, **decision.params)
            ev = self.store.record(tool.name, target, result, decision.params)
            self.log(f"        -> {ev.status}: {result.summary}")

        return self.store.report()
