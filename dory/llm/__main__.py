"""Small command-line utility.

    python -m dory.llm providers           # lists the supported providers
    python -m dory.llm check               # tests the connection with the current config
    python -m dory.llm check --provider ollama --model llama3.1
"""
from __future__ import annotations

import argparse
import sys

from . import PROVIDERS, LLMError, make_client


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dory.llm")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("providers", help="list the supported providers")
    chk = sub.add_parser("check", help="test the connection to the LLM")
    chk.add_argument("--provider")
    chk.add_argument("--model")
    chk.add_argument("--url", dest="base_url")
    args = ap.parse_args(argv)

    if args.cmd == "providers":
        for p in PROVIDERS.values():
            chiave = p.key_env or "no key"
            print(f"{p.name:<11} {p.kind:<9} {chiave:<20} {p.note}")
        return 0

    try:
        client = make_client(provider=args.provider, model=args.model,
                             base_url=args.base_url)
        print(f"[DORY] trying {client.describe()} ...")
        reply = client.chat("Reply with the single word: OK", "Are you reachable?")
    except LLMError as e:
        print(f"[DORY] ERROR: {e}")
        return 1
    print(f"[DORY] model reply: {reply.strip()[:200]}")
    print("[DORY] connection OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
