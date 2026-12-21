"""Fa girare l'AGENTE con il cervello finto (offline, senza LLM).

Uso:
    python examples/run_agent.py https://example.com

ATTENZIONE: usa SOLO su bersagli che sei autorizzato a testare.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.agent import Agent
from dory.brain.fake_brain import FakeBrain
from dory.evidence import EvidenceStore
from dory.tools.web_recon import WebReconTool


def main() -> None:
    show_banner()
    if len(sys.argv) < 2:
        print("Uso: python examples/run_agent.py <url-o-dominio>")
        raise SystemExit(1)
    target = sys.argv[1]

    # il "menu'" degli strumenti: nome -> strumento
    tools = {t.name: t for t in [WebReconTool()]}

    brain = FakeBrain()
    store = EvidenceStore()
    agent = Agent(brain, tools, store)

    report = agent.run(objective="Scopri le tecnologie del sito", target=target)
    print(report)
    print(f"\n[DORY] prove su disco: {store.path}")


if __name__ == "__main__":
    main()
