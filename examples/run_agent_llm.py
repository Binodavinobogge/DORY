"""Fa girare l'AGENTE con un cervello LLM VERO.

Di default usa un modello locale via LM Studio (http://localhost:1234/v1).
Per cambiarlo, imposta le variabili d'ambiente DORY_LLM_URL / DORY_LLM_MODEL /
DORY_LLM_KEY prima di lanciare.

Uso:
    python examples/run_agent_llm.py https://example.com

ATTENZIONE: usa SOLO su bersagli che sei autorizzato a testare.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.agent import Agent
from dory.brain.llm_brain import LLMBrain
from dory.evidence import EvidenceStore
from dory.tools.web_recon import WebReconTool


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: python examples/run_agent_llm.py <url-o-dominio>")
        raise SystemExit(1)
    target = sys.argv[1]

    tools = {t.name: t for t in [WebReconTool()]}
    brain = LLMBrain()          # legge URL/modello/chiave dalle variabili d'ambiente
    store = EvidenceStore()
    agent = Agent(brain, tools, store)

    print(f"[DORY] cervello: LLM su {brain.base_url} (modello: {brain.model})\n")
    try:
        report = agent.run(objective="Scopri le tecnologie del sito", target=target)
    except RuntimeError as e:
        print(f"[DORY] ERRORE: {e}")
        print("[DORY] Suggerimento: in LM Studio apri la scheda 'Developer' / "
              "'Local Server', carica un modello e premi 'Start Server'.")
        raise SystemExit(1)

    print(report)
    print(f"\n[DORY] prove su disco: {store.path}")


if __name__ == "__main__":
    main()
