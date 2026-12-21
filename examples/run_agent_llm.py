"""Fa girare l'AGENTE con un cervello LLM VERO, a tua scelta.

Scegli il modello con gli argomenti, con le variabili d'ambiente
(DORY_LLM_PROVIDER, DORY_LLM_MODEL, DORY_LLM_URL, DORY_LLM_KEY) oppure con un
file dory-llm.json. Elenco dei fornitori: python -m dory.llm providers

Esempi:
    python examples/run_agent_llm.py scanme.nmap.org                          # LM Studio locale
    python examples/run_agent_llm.py scanme.nmap.org --provider ollama --model llama3.1
    python examples/run_agent_llm.py scanme.nmap.org --provider anthropic     # serve ANTHROPIC_API_KEY
    python examples/run_agent_llm.py scanme.nmap.org --provider openai --model <modello>

ATTENZIONE: usa SOLO su bersagli che sei autorizzato a testare.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.agent import Agent
from dory.brain.llm_brain import LLMBrain
from dory.evidence import EvidenceStore
from dory.llm import LLMError
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    ap = argparse.ArgumentParser(description="Agente DORY con cervello LLM")
    ap.add_argument("target", help="URL o dominio AUTORIZZATO")
    ap.add_argument("--provider", help="es. anthropic, openai, ollama, lmstudio, gemini...")
    ap.add_argument("--model", help="nome del modello")
    ap.add_argument("--url", dest="base_url", help="URL di un server OpenAI-compatibile")
    ap.add_argument("--objective", default="Ricognizione del bersaglio: tecnologie, "
                                           "servizi esposti e punti da approfondire")
    ap.add_argument("--max-steps", type=int, default=8)
    args = ap.parse_args()

    # diamo al modello solo gli strumenti davvero installati su questo PC
    tools = {n: t for n, t in default_tools().items()
             if not getattr(t, "binary", None) or shutil.which(t.binary)}

    try:
        brain = LLMBrain(provider=args.provider, model=args.model, base_url=args.base_url)
    except LLMError as e:
        print(f"[DORY] ERRORE di configurazione: {e}")
        raise SystemExit(1)

    store = EvidenceStore()
    agent = Agent(brain, tools, store, max_steps=args.max_steps)
    print(f"[DORY] cervello: {brain.client.describe()}")
    print(f"[DORY] strumenti disponibili ({len(tools)}): {', '.join(tools)}\n")
    try:
        report = agent.run(objective=args.objective, target=args.target)
    except LLMError as e:
        print(f"[DORY] ERRORE: {e}")
        print("[DORY] Prova prima: python -m dory.llm check")
        raise SystemExit(1)

    print(report)
    print(f"\n[DORY] prove su disco: {store.path}")


if __name__ == "__main__":
    main()
