"""Start the dashboard: python -m dory.web [--db dory.db] [--host 127.0.0.1] [--port 8787]"""
from __future__ import annotations

import argparse

from ..banner import show_banner
from .server import serve


def main() -> None:
    ap = argparse.ArgumentParser(description="DORY web dashboard (read-only).")
    ap.add_argument("--db", default="dory.db", help="path to the SQLite database")
    ap.add_argument("--host", default="127.0.0.1",
                    help="listen address (default: local only)")
    ap.add_argument("--port", type=int, default=8787, help="port (default 8787)")
    args = ap.parse_args()
    show_banner(subtitle="web dashboard")
    serve(db_path=args.db, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
