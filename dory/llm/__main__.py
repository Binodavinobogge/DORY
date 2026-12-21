"""Piccola utility da riga di comando.

    python -m dory.llm providers           # elenca i fornitori supportati
    python -m dory.llm check               # prova la connessione con la config attuale
    python -m dory.llm check --provider ollama --model llama3.1
"""
from __future__ import annotations

import argparse
import sys

from . import PROVIDERS, LLMError, make_client


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dory.llm")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("providers", help="elenca i fornitori supportati")
    chk = sub.add_parser("check", help="prova la connessione all'LLM")
    chk.add_argument("--provider")
    chk.add_argument("--model")
    chk.add_argument("--url", dest="base_url")
    args = ap.parse_args(argv)

    if args.cmd == "providers":
        for p in PROVIDERS.values():
            chiave = p.key_env or "nessuna chiave"
            print(f"{p.name:<11} {p.kind:<9} {chiave:<20} {p.note}")
        return 0

    try:
        client = make_client(provider=args.provider, model=args.model,
                             base_url=args.base_url)
        print(f"[DORY] provo {client.describe()} ...")
        reply = client.chat("Rispondi solo con la parola: OK", "Sei raggiungibile?")
    except LLMError as e:
        print(f"[DORY] ERRORE: {e}")
        return 1
    print(f"[DORY] risposta del modello: {reply.strip()[:200]}")
    print("[DORY] collegamento OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
