"""Fa girare l'agente con PIU' strumenti (dal catalogo) e il cervello finto.

Uso:
    python examples/run_agent_multi.py scanme.nmap.org

NOTA sul bersaglio: 'scanme.nmap.org' e' l'host che il progetto Nmap mette a
disposizione APPOSTA per provare le scansioni. 127.0.0.1 (il tuo PC) e' un'altra
scelta sicura. Non scansionare host di terzi senza autorizzazione.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.agent import Agent
from dory.brain.fake_brain import FakeBrain
from dory.evidence import EvidenceStore
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    target = sys.argv[1] if len(sys.argv) > 1 else "scanme.nmap.org"

    tools = default_tools()
    print(f"[DORY] strumenti disponibili: {', '.join(tools)}")

    brain = FakeBrain()
    store = EvidenceStore()
    agent = Agent(brain, tools, store)

    report = agent.run(objective="Ricognizione di base del bersaglio", target=target)
    print(report)
    print(f"\n[DORY] prove su disco: {store.path}")


if __name__ == "__main__":
    main()
