"""Like run_agent_multi, but saves evidence in the SQLite DATABASE instead of JSONL.

Usage:
    python examples/run_agent_db.py scanme.nmap.org

Then you can see the run in the dashboard:
    python -m dory.web --db dory.db
and generate the report from the database with examples/make_report_db.py.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.agent import Agent
from dory.brain.fake_brain import FakeBrain
from dory.db import SqliteEvidenceStore
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    target = sys.argv[1] if len(sys.argv) > 1 else "scanme.nmap.org"
    objective = "Basic reconnaissance of the target"

    tools = default_tools()
    brain = FakeBrain()
    store = SqliteEvidenceStore(db_path="dory.db", objective=objective, target=target)
    agent = Agent(brain, tools, store)

    report = agent.run(objective=objective, target=target)
    print(report)
    print(f"\n[DORY] evidence saved in the database: dory.db (run {store.run_id})")
    print("[DORY] view them with:  python -m dory.web --db dory.db")


if __name__ == "__main__":
    main()
