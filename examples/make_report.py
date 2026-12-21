"""Generates a Markdown report from a run of evidence.

Usage:
    python examples/make_report.py                     # uses the last run
    python examples/make_report.py evidence/20261218-120000   # a specific run

The report is saved as `report.md` inside the run folder.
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
        print("Error:", e)
        print("Hint: run an agent first, e.g. "
              "python examples/run_agent_rules.py scanme.nmap.org")
        sys.exit(1)
    print("Report written to:", path)


if __name__ == "__main__":
    main()
