"""Avvio della dashboard: python -m dory.web [--db dory.db] [--host 127.0.0.1] [--port 8787]"""
from __future__ import annotations

import argparse

from ..banner import show_banner
from .server import serve


def main() -> None:
    ap = argparse.ArgumentParser(description="Dashboard web di DORY (sola lettura).")
    ap.add_argument("--db", default="dory.db", help="percorso del database SQLite")
    ap.add_argument("--host", default="127.0.0.1",
                    help="indirizzo di ascolto (default solo locale)")
    ap.add_argument("--port", type=int, default=8787, help="porta (default 8787)")
    args = ap.parse_args()
    show_banner(subtitle="dashboard web")
    serve(db_path=args.db, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
