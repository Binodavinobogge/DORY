"""Runs the agent with MORE tools (from the catalog) and the fake brain.

Usage:
    python examples/run_agent_multi.py scanme.nmap.org

NOTE on the target: 'scanme.nmap.org' is the host the Nmap project provides ON
PURPOSE to try scans against. 127.0.0.1 (your machine) is another safe choice.
Don't scan third-party hosts without authorization.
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
    print(f"[DORY] available tools: {', '.join(tools)}")

    brain = FakeBrain()
    store = EvidenceStore()
    agent = Agent(brain, tools, store)

    report = agent.run(objective="Basic reconnaissance of the target", target=target)
    print(report)
    print(f"\n[DORY] evidence on disk: {store.path}")


if __name__ == "__main__":
    main()
