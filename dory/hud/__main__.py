"""python -m dory.hud <target>  ->  one agent run inside the live HUD."""
from __future__ import annotations

import argparse
import sys

from ..banner import show_banner
from .app import hud_supported, run_with_hud


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dory.hud",
                                 description="Run the DORY agent inside the live HUD.")
    ap.add_argument("target", help="host, IP or URL you are AUTHORIZED to test")
    ap.add_argument("--brain", choices=("rules", "fake", "llm"), default="rules")
    ap.add_argument("--provider", help="LLM provider (with --brain llm)")
    ap.add_argument("--model", help="LLM model (with --brain llm)")
    ap.add_argument("--db", default="dory.db", help="SQLite database (default dory.db)")
    ap.add_argument("--mute", action="store_true", help="no sound at all")
    ap.add_argument("--no-music", action="store_true", help="effects only, no background beat")
    ap.add_argument("-y", "--yes", action="store_true",
                    help="skip the question: I confirm I am authorized")
    args = ap.parse_args(argv)

    from ..__main__ import valid_target
    if not valid_target(args.target):
        print("invalid target: use a host, an IP or a URL, no spaces.")
        return 2
    if not args.yes:
        show_banner()
        ans = input(f"  are you AUTHORIZED to test {args.target}? [y/N] ").strip().lower()
        if ans not in ("y", "yes", "s", "si", "sì"):
            print("  ok, doing nothing.")
            return 1
    if not hud_supported():
        print("this terminal can't show the HUD (not a terminal, no Unicode, or "
              "DORY_NO_HUD set): use python -m dory instead.")
        return 2

    from ..agent import Agent
    from ..db import SqliteEvidenceStore
    from ..tools.catalog import default_tools

    if args.brain == "fake":
        from ..brain.fake_brain import FakeBrain
        from ..tools.web_recon import WebReconTool
        brain, tools = FakeBrain(), {"web_recon": WebReconTool()}
        objective = "Find out which technologies the site uses"
    elif args.brain == "llm":
        from ..brain.llm_brain import LLMBrain
        from ..__main__ import _installed
        brain = LLMBrain(provider=args.provider, model=args.model)
        tools = _installed(default_tools())
        objective = ("Reconnaissance of the target: technologies, exposed services "
                     "and things worth a closer look")
    else:
        from ..brain.rule_brain import RuleBrain
        brain, tools = RuleBrain(), default_tools()
        objective = "Basic reconnaissance of the target"

    store = SqliteEvidenceStore(db_path=args.db, objective=objective, target=args.target)

    def factory(log, on_event, cancel):
        return Agent(brain, tools, store, log=log, on_event=on_event, cancel=cancel)

    try:
        report = run_with_hud(factory, args.target, objective, brain, store,
                              intro=[f"$ python -m dory.hud {args.target} --brain {args.brain}", ""],
                              sound=not args.mute, music=not args.no_music)
    except KeyboardInterrupt:
        print("\n  run stopped.")
        return 130
    print(report)
    print(f"\n  evidence saved in {args.db} (run {store.run_id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
