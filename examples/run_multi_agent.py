"""MULTI-AGENTE: piu' agenti in parallelo su piu' bersagli.

Uso:
    python examples/run_multi_agent.py scanme.nmap.org 127.0.0.1 example.com

Ogni bersaglio diventa una run separata nello stesso database SQLite (dory.db).
Alla fine vedi un riepilogo; i dettagli sono nella dashboard (python -m dory.web).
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
    jobs = [AgentJob(target=t, objective="Ricognizione di base") for t in targets]

    tools = default_tools()

    # ogni agente ha il SUO cervello e la SUA run nello stesso database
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

    print(f"[DORY] lancio {len(jobs)} agenti in parallelo su: {', '.join(targets)}\n")

    def on_done(res: JobResult) -> None:
        stato = "ERRORE" if res.error else "ok"
        print(f"[DORY] finito {res.target} ({stato}) - run {res.run_id}")

    results = multi.run(jobs, on_done=on_done)

    print("\n===== RIEPILOGO =====")
    for r in results:
        if r.error:
            print(f"- {r.target}: errore {r.error}")
        else:
            n = r.report.count("\n[OK]") + r.report.count("[OK]")
            print(f"- {r.target}: run {r.run_id}")
    print("\n[DORY] dettagli nella dashboard:  python -m dory.web --db dory.db")


if __name__ == "__main__":
    main()
