"""Try the web recon tool ON ITS OWN, without an LLM.

Shows DORY's minimal loop: run a tool -> save the evidence -> print a report.

Usage:
    python examples/run_web_recon.py https://example.com

WARNING: use ONLY on targets you are authorized to test.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.evidence import EvidenceStore
from dory.tools.web_recon import WebReconTool


def main() -> None:
    show_banner()
    if len(sys.argv) < 2:
        print("Usage: python examples/run_web_recon.py <url-or-domain>")
        raise SystemExit(1)
    target = sys.argv[1]

    tool = WebReconTool()
    store = EvidenceStore()

    print(f"[DORY] running '{tool.name}' on {target} ...")
    result = tool.run(target)
    ev = store.record(tool.name, target, result)
    print(f"[DORY] evidence saved: {ev.id} (status: {ev.status})")
    print()
    print(store.report())
    print()
    print(f"[DORY] evidence on disk: {store.path}")


if __name__ == "__main__":
    main()
