"""Generates a Markdown report by reading evidence from the SQLite DATABASE.

Usage:
    python examples/make_report_db.py             # last run in the database
    python examples/make_report_db.py <run_id>    # a specific run
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory import db, report


def main() -> None:
    show_banner()
    db_path = "dory.db"
    if len(sys.argv) > 1:
        run_id = sys.argv[1]
    else:
        runs = db.list_runs(db_path)
        if not runs:
            print("No run in the database. Run examples/run_agent_db.py first")
            return
        run_id = runs[0]["run_id"]  # the most recent

    out = report.generate_from_db(db_path, run_id)
    print(f"[DORY] report saved to: {out}")


if __name__ == "__main__":
    main()
