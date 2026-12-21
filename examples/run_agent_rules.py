"""Agente con il cervello a REGOLE (gratis) e piu' strumenti dal catalogo.

Uso:
    python examples/run_agent_rules.py scanme.nmap.org

ATTENZIONE: usa SOLO su bersagli autorizzati (tuoi, lab, scanme.nmap.org).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.agent import Agent
from dory.brain.rule_brain import RuleBrain
from dory.evidence import EvidenceStore
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    target = sys.argv[1] if len(sys.argv) > 1 else "scanme.nmap.org"
    tools = default_tools()
    agent = Agent(RuleBrain(), tools, EvidenceStore())
    print(agent.run(objective="Ricognizione di base del bersaglio", target=target))


if __name__ == "__main__":
    main()
