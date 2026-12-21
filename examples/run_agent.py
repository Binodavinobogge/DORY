"""Runs the AGENT with the fake brain (offline, no LLM).

Usage:
    python examples/run_agent.py https://example.com

WARNING: use ONLY on targets you are authorized to test.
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
        print("Usage: python examples/run_agent.py <url-or-domain>")
        raise SystemExit(1)
    target = sys.argv[1]

    # the tool "menu": name -> tool
    tools = {t.name: t for t in [WebReconTool()]}

    brain = FakeBrain()
    store = EvidenceStore()
    agent = Agent(brain, tools, store)

    report = agent.run(objective="Find out the site's technologies", target=target)
    print(report)
    print(f"\n[DORY] evidence on disk: {store.path}")


if __name__ == "__main__":
    main()
