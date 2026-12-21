"""Runs the AGENT with a REAL LLM brain, your choice.

Pick the model with arguments, with environment variables
(DORY_LLM_PROVIDER, DORY_LLM_MODEL, DORY_LLM_URL, DORY_LLM_KEY) or with a
dory-llm.json file. List the providers: python -m dory.llm providers

Examples:
    python examples/run_agent_llm.py scanme.nmap.org                          # local LM Studio
    python examples/run_agent_llm.py scanme.nmap.org --provider ollama --model llama3.1
    python examples/run_agent_llm.py scanme.nmap.org --provider anthropic     # needs ANTHROPIC_API_KEY
    python examples/run_agent_llm.py scanme.nmap.org --provider openai --model <model>

WARNING: use ONLY on targets you are authorized to test.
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
    ap = argparse.ArgumentParser(description="DORY agent with an LLM brain")
    ap.add_argument("target", help="an AUTHORIZED URL or domain")
    ap.add_argument("--provider", help="e.g. anthropic, openai, ollama, lmstudio, gemini...")
    ap.add_argument("--model", help="model name")
    ap.add_argument("--url", dest="base_url", help="URL of an OpenAI-compatible server")
    ap.add_argument("--objective", default="Reconnaissance of the target: technologies, "
                                           "exposed services and things worth a closer look")
    ap.add_argument("--max-steps", type=int, default=8)
    args = ap.parse_args()

    # give the model only the tools actually installed on this machine
    tools = {n: t for n, t in default_tools().items()
             if not getattr(t, "binary", None) or shutil.which(t.binary)}

    try:
        brain = LLMBrain(provider=args.provider, model=args.model, base_url=args.base_url)
    except LLMError as e:
        print(f"[DORY] CONFIG ERROR: {e}")
        raise SystemExit(1)

    store = EvidenceStore()
    agent = Agent(brain, tools, store, max_steps=args.max_steps)
    print(f"[DORY] brain: {brain.client.describe()}")
    print(f"[DORY] available tools ({len(tools)}): {', '.join(tools)}\n")
    try:
        report = agent.run(objective=args.objective, target=args.target)
    except LLMError as e:
        print(f"[DORY] ERROR: {e}")
        print("[DORY] Try first: python -m dory.llm check")
        raise SystemExit(1)

    print(report)
    print(f"\n[DORY] evidence on disk: {store.path}")


if __name__ == "__main__":
    main()
