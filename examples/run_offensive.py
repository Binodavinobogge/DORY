"""Demonstrates the OFFENSIVE modules: opt-in + scope + sandbox.

Use ONLY on systems you are authorized for.

This example attacks NOTHING: it shows how the "guard" works.
The offensive modules only start if:
  1. you set the environment variable  DORY_OFFENSIVE=1
  2. you put the target in a scope file (default dory-scope.txt)

Try:
    python examples/run_offensive.py                 # all blocked (opt-in off)
    DORY_OFFENSIVE=1 python examples/run_offensive.py   # blocked: no scope
    # create dory-scope.txt with a line 'localhost', then:
    DORY_OFFENSIVE=1 python examples/run_offensive.py localhost
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dory.banner import show_banner
from dory.offensive import authorize, offensive_enabled, offensive_tools
from dory.offensive.catalog import offensive_tools as _force
from dory.sandbox import available_backend, describe_backend


def main() -> None:
    show_banner()
    target = sys.argv[1] if len(sys.argv) > 1 else "localhost"

    print(f"[DORY] offensive opt-in on? {offensive_enabled()}")
    print(f"[DORY] sandbox available: {available_backend()} "
          f"-> {describe_backend()}\n")

    auth = authorize(target)
    print(f"[DORY] authorization for '{target}': "
          f"{'YES' if auth.allowed else 'NO'} - {auth.reason}\n")

    # list the offensive modules (force=True only to SHOW them here;
    # in real use they appear only with the opt-in on)
    tools = _force(force=True)
    print(f"[DORY] defined offensive modules: {', '.join(tools)}")
    print("[DORY] (in the normal catalog they appear only with DORY_OFFENSIVE=1)\n")

    # try to start a module: if not authorized, it refuses on its own
    tool = tools["sqlmap"]
    res = tool.run(target, profile="detect")
    print(f"[DORY] sqlmap -> status={res.status}")
    print(f"        {res.summary}")


if __name__ == "__main__":
    main()
