"""Genera un report Markdown leggendo le prove dal DATABASE SQLite.

Uso:
    python examples/make_report_db.py             # ultima run nel database
    python examples/make_report_db.py <run_id>    # una run specifica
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
            print("Nessuna run nel database. Lancia prima examples/run_agent_db.py")
            return
        run_id = runs[0]["run_id"]  # la piu' recente

    out = report.generate_from_db(db_path, run_id)
    print(f"[DORY] report salvato in: {out}")


if __name__ == "__main__":
    main()
