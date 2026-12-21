"""Come run_agent_multi, ma salva le prove nel DATABASE SQLite invece che in JSONL.

Uso:
    python examples/run_agent_db.py scanme.nmap.org

Poi puoi vedere la run nella dashboard:
    python -m dory.web --db dory.db
e generare il report dal database con examples/make_report_db.py.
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
    objective = "Ricognizione di base del bersaglio"

    tools = default_tools()
    brain = FakeBrain()
    store = SqliteEvidenceStore(db_path="dory.db", objective=objective, target=target)
    agent = Agent(brain, tools, store)

    report = agent.run(objective=objective, target=target)
    print(report)
    print(f"\n[DORY] prove salvate nel database: dory.db (run {store.run_id})")
    print("[DORY] guardale con:  python -m dory.web --db dory.db")


if __name__ == "__main__":
    main()
