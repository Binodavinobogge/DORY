"""Genera un report Markdown da una run di prove.

Uso:
    python examples/make_report.py                     # usa l'ultima run
    python examples/make_report.py evidence/20261218-120000   # una run precisa

Il report viene salvato come `report.md` dentro la cartella della run.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.report import generate


def main() -> None:
    show_banner()
    run_dir = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        path = generate(run_dir)
    except FileNotFoundError as e:
        print("Errore:", e)
        print("Suggerimento: lancia prima un agente, es. "
              "python examples/run_agent_rules.py scanme.nmap.org")
        sys.exit(1)
    print("Report scritto in:", path)


if __name__ == "__main__":
    main()
