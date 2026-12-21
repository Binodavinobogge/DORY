"""MULTI-AGENT: several agents in parallel over several targets.

Usage:
    python examples/run_multi_agent.py scanme.nmap.org 127.0.0.1 example.com

Each target becomes a separate run in the same SQLite database (dory.db).
At the end you get a summary; the details are in the dashboard (python -m dory.web).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.brain.fake_brain import FakeBrain
from dory.db import SqliteEvidenceStore
from dory.multi import AgentJob, JobResult, MultiAgent
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    targets = sys.argv[1:] or ["scanme.nmap.org", "127.0.0.1", "example.com"]
    jobs = [AgentJob(target=t, objective="Basic reconnaissance") for t in targets]

    tools = default_tools()

    # each agent has its OWN brain and its OWN run in the same database
    def store_factory(job: AgentJob) -> SqliteEvidenceStore:
        return SqliteEvidenceStore(db_path="dory.db",
                                   objective=job.objective, target=job.target)

    multi = MultiAgent(
        brain_factory=FakeBrain,
        tools=tools,
        store_factory=store_factory,
        max_steps=10,
        max_workers=4,
    )

    print(f"[DORY] launching {len(jobs)} agents in parallel on: {', '.join(targets)}\n")

    def on_done(res: JobResult) -> None:
        state = "ERROR" if res.error else "ok"
        print(f"[DORY] finished {res.target} ({state}) - run {res.run_id}")

    results = multi.run(jobs, on_done=on_done)

    print("\n===== SUMMARY =====")
    for r in results:
        if r.error:
            print(f"- {r.target}: error {r.error}")
        else:
            n = r.report.count("\n[OK]") + r.report.count("[OK]")
            print(f"- {r.target}: run {r.run_id}")
    print("\n[DORY] details in the dashboard:  python -m dory.web --db dory.db")


if __name__ == "__main__":
    main()
