"""Runs ONE single tool from the catalog and shows its result.

Useful when the "brain" (a person, or an AI assistant in chat) drives DORY by hand:
the brain says which tool to use, you run it here, paste the result back,
and the brain decides the next move.

Usage:
    python examples/run_tool.py <tool> <target> [param=value ...]
Examples:
    python examples/run_tool.py web_recon scanme.nmap.org
    python examples/run_tool.py nmap scanme.nmap.org profile=service

WARNING: use ONLY on authorized targets (yours, labs, scanme.nmap.org).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.evidence import EvidenceStore
from dory.tools.catalog import default_tools


def main() -> None:
    show_banner()
    if len(sys.argv) < 3:
        print("Usage: python examples/run_tool.py <tool> <target> [param=value ...]")
        print("Tools:", ", ".join(default_tools()))
        raise SystemExit(1)

    name, target = sys.argv[1], sys.argv[2]
    params = {}
    for arg in sys.argv[3:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            params[k] = v

    tools = default_tools()
    if name not in tools:
        print(f"Tool '{name}' not in the catalog. Available: {', '.join(tools)}")
        raise SystemExit(1)

    tool = tools[name]
    store = EvidenceStore()
    print(f"[DORY] running '{name}' on {target} (params={params or '{}'}) ...\n")
    result = tool.run(target, **params)
    ev = store.record(name, target, result, params)

    print(f"RESULT: {result.status}")
    print(f"SUMMARY: {result.summary}\n")
    d = result.data or {}
    if d.get("stdout"):
        print("--- OUTPUT ---")
        print(d["stdout"].strip()[:4000])
    elif d.get("technologies") is not None:
        print("--- DETAILS ---")
        print("status_code:", d.get("status_code"))
        print("title:", d.get("title"))
        print("technologies:", d.get("technologies"))
    if result.error:
        print("ERROR:", result.error)
    print(f"\n[DORY] evidence saved to: {store.path} (id {ev.id})")


if __name__ == "__main__":
    main()
