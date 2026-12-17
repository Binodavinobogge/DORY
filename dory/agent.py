"""L'AGENTE: il ciclo cervello + strumenti + prove.

Ad ogni passo: chiede al cervello il prossimo passo (con il suo ragionamento),
esegue lo strumento scelto, salva la prova. Si ferma quando il cervello dice
"stop" (con una conclusione) o al limite di passi.
"""
from __future__ import annotations

from .brain.base import Brain
from .evidence import EvidenceStore
from .tools.base import Tool


class Agent:
    def __init__(self, brain: Brain, tools: dict[str, Tool],
                 store: EvidenceStore, max_steps: int = 12):
        self.brain = brain
        self.tools = tools
        self.store = store
        self.max_steps = max_steps

    def run(self, objective: str, target: str) -> str:
        print(f"[DORY] obiettivo: {objective}")
        print(f"[DORY] bersaglio: {target}\n")

        for passo in range(1, self.max_steps + 1):
            decision = self.brain.decide(objective, self.tools, self.store.items)

            if decision.thought:
                print(f"[DORY] passo {passo} - ragiono: {decision.thought}")

            if decision.action == "stop":
                print(f"[DORY] passo {passo}: STOP - {decision.reason}")
                if decision.conclusion:
                    print(f"[DORY] conclusione: {decision.conclusion}")
                break

            tool = self.tools.get(decision.tool)
            if tool is None:
                print(f"[DORY] passo {passo}: strumento sconosciuto '{decision.tool}', mi fermo.")
                break

            extra = f" params={decision.params}" if decision.params else ""
            print(f"[DORY] passo {passo}: uso '{tool.name}'{extra} - {decision.reason}")
            result = tool.run(target, **decision.params)
            ev = self.store.record(tool.name, target, result, decision.params)
            print(f"        -> {ev.status}: {result.summary}")

        print()
        return self.store.report()
