"""python -m dory  ->  banner + interactive menu.

In a terminal a numbered menu shows up: type the number and press enter.
If the input isn't a terminal (script, CI, pipe), or with DORY_NO_MENU=1, it
just prints the banner and the list of commands, like before, and exits.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from .banner import CYAN, DIM, GREEN, RED, RESET, _can_encode, _use_color, show_banner
from .tools.target import parse_target

COMANDI = """\
  useful commands:
    python examples/run_agent.py <url>          agent with the fake brain (offline)
    python examples/run_agent_rules.py <host>   rule-based agent
    python examples/run_agent_llm.py <host>     agent with a real LLM
    python examples/run_tool.py <tool> <host>   run a single tool
    python -m dory.llm providers                supported LLM providers
    python -m dory.web --db dory.db             local dashboard of your runs

  python -m dory in a terminal opens the interactive menu (DORY_NO_MENU=1 to skip it).
  agent runs open the live HUD: --no-hud (or DORY_NO_HUD=1) for plain text,
  --mute (or DORY_SOUND=0) for no sound, DORY_MUSIC=0 for effects only.
  python -m dory.hud <target> runs one agent straight into the HUD.
  DORY_NO_BANNER=1 hides the banner, NO_COLOR=1 turns colors off.
"""

DB_PATH = "dory.db"

# target: host, IP or URL. no spaces or shell characters.
_TARGET_RE = re.compile(r"^[A-Za-z0-9._:/\-\[\]%?=&#~@+]{1,300}$")


class _Esci(Exception):
    """The user wants to quit DORY (0, 'q', Ctrl+D)."""


def valid_target(text: str) -> bool:
    """True if it looks like a reasonable host / IP / URL."""
    t = text.strip()
    if not t or not _TARGET_RE.match(t):
        return False
    try:
        parse_target(t).port
    except ValueError:
        return False
    return any(c.isalnum() for c in t)


@dataclass
class Voce:
    key: str
    label: str
    action: Callable[["Menu"], None]


class Menu:
    """Numbered menu. input/output can be swapped (so it can be tested)."""

    def __init__(self, input_fn: Callable[[str], str] = input,
                 out: Optional[Callable[[str], None]] = None,
                 color: bool = False, unicode: bool = True,
                 hud: bool = False, sound: bool = True) -> None:
        self._input = input_fn
        self._out = out or (lambda s: print(s, flush=True))
        self.color = color
        self.unicode = unicode  # False: all-ASCII frame (old consoles)
        self.hud = hud          # True: agent runs open the live HUD
        self.sound = sound
        self.last_choice = ""
        self.voci = [
            Voce("1", "agent, rule-based     (free, more tools)", _azione_regole),
            Voce("2", "agent, real LLM       (pick your model)", _azione_llm),
            Voce("3", "list tools            (which are installed)", _azione_elenco),
            Voce("4", "supported LLM providers", _azione_providers),
            Voce("5", "test the LLM connection", _azione_check_llm),
            Voce("6", "last run report       (from the database)", _azione_report),
            Voce("7", "web dashboard         (local only)", _azione_web),
            Voce("0", "exit", _azione_esci),
        ]

    # ---------------------------------------------------------------- output
    def paint(self, code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if self.color else text

    def say(self, text: str = "") -> None:
        self._out(text)

    def ask(self, prompt: str) -> str:
        try:
            return self._input(prompt).strip()
        except EOFError:
            raise _Esci()

    def confirm(self, question: str) -> bool:
        return self.ask(f"  {question} [y/N] ").lower() in ("y", "yes", "s", "si", "sì")

    def ask_target(self, hint: str = "e.g. scanme.nmap.org") -> Optional[str]:
        """Asks for the target and the authorization confirmation. None = cancelled."""
        for _ in range(3):
            t = self.ask(f"  target ({hint}, enter to cancel): ")
            if not t:
                self.say("  cancelled.")
                return None
            if valid_target(t):
                break
            self.say(self.paint(RED, "  invalid target: use a host, an IP or a URL, no spaces."))
        else:
            self.say("  too many attempts, back to the menu.")
            return None
        if not self.confirm(f"are you AUTHORIZED to test {t}?"):
            self.say("  ok, doing nothing.")
            return None
        return t

    def show(self) -> None:
        tl, tr, bl, br, h, vb = ("┌", "┐", "└", "┘", "─", "│") if self.unicode \
            else ("+", "+", "+", "+", "-", "|")
        width = 58
        title = "[ DORY :: MENU ]"
        self.say(self.paint(CYAN, f"  {tl}{h}{title}{h * (width - len(title) - 1)}{tr}"))
        for v in self.voci:
            row = f" [{v.key}] {v.label}".ljust(width)
            row = row.replace(f"[{v.key}]", self.paint(GREEN, f"[{v.key}]"), 1)
            self.say(f"  {self.paint(CYAN, vb)}{row}{self.paint(CYAN, vb)}")
        self.say(self.paint(CYAN, f"  {bl}{h * width}{br}"))

    # ------------------------------------------------------------------ loop
    def _valid_keys(self) -> set[str]:
        return {v.key for v in self.voci} - {"0"}

    def run_once(self, choice: str) -> None:
        """Runs a choice. Ctrl+C during an action goes back to the menu."""
        choice = choice.strip().lower()
        if choice in ("q", "quit", "exit", "esci"):
            choice = "0"
        voce = next((v for v in self.voci if v.key == choice), None)
        if voce is None:
            self.say(self.paint(RED, f"  '{choice}' is not a valid choice: type a number from 0 to 7."))
            return
        self.last_choice = choice
        try:
            voce.action(self)
        except _Esci:
            raise
        except KeyboardInterrupt:
            self.say("\n  interrupted, back to the menu.")
        except Exception as e:  # a broken action must not close DORY
            self.say(self.paint(RED, f"  error: {e}"))

    def loop(self) -> None:
        while True:
            self.say()
            self.show()
            try:
                choice = self.ask(self.paint(GREEN, "  dory> "))
            except KeyboardInterrupt:
                raise _Esci()
            if not choice:
                continue
            self.run_once(choice)
            if choice.lower() in self._valid_keys():
                try:
                    self.ask(self.paint(DIM, "  (press enter to go back to the menu) "))
                except KeyboardInterrupt:
                    raise _Esci()


# ------------------------------------------------------------------ azioni
def _store(objective: str, target: str):
    from .db import SqliteEvidenceStore
    return SqliteEvidenceStore(db_path=DB_PATH, objective=objective, target=target)


def _installed(tools: dict) -> dict:
    return {n: t for n, t in tools.items()
            if not t.missing()}


def _run_agent(m: Menu, brain, tools: dict, objective: str, target: str,
               store, offensive: bool = False) -> None:
    """Runs the agent: inside the live HUD when the terminal can, else plain.

    offensive=False is a recon run: the HUD stays green and, when it's done,
    DORY offers the offensive follow-up. offensive=True is the confirmed attack
    run: the HUD is red and there's no further offer.
    """
    from .agent import Agent

    if m.hud:
        from .hud import run_with_hud

        voce = next((v for v in m.voci if v.key == m.last_choice), None)
        mode = "OFFENSIVE (confirmed)" if offensive else "authorized: yes"
        intro = ["$ python -m dory", "",
                 f"dory> {m.last_choice}" + (f"   {voce.label.split('(')[0].strip()}" if voce else ""),
                 f"  target: {target}", f"  {mode}", ""]

        def factory(log, on_event, cancel):
            return Agent(brain, tools, store, log=log, on_event=on_event, cancel=cancel)

        report = run_with_hud(factory, target, objective, brain, store,
                              menu_key=m.last_choice, intro=intro, sound=m.sound,
                              offensive=offensive)
        m.say(report)
    else:
        agent = Agent(brain, tools, store, log=m.say)
        m.say(agent.run(objective=objective, target=target))
    _fine_run(m, store)
    if not offensive:
        _offensive_followup(m, target, store)


def _fine_run(m: Menu, store) -> None:
    m.say(f"\n  evidence saved in {DB_PATH} (run {store.run_id})")
    m.say("  view it with option [7], or get the report with [6].")


def _offensive_followup(m: Menu, target: str, recon_store) -> None:
    """After recon: show what was found and, ONLY with the person's explicit
    confirmation, move on to the offensive modules on that target.

    The confirmation is the button: it authorizes exactly this target for this
    run, in place of the scope file. DORY never moves from recon to attack on
    its own, and nothing offensive starts outside an isolated environment.
    """
    from .brain.facts import Facts
    from .offensive.brain import plan, recon_summary
    from .offensive.catalog import docker_offensive_tools
    from .offensive.guard import offensive_enabled

    items = list(recon_store.items)
    m.say("")
    m.say(m.paint(CYAN, "  what recon found:"))
    for line in recon_summary(items):
        m.say("    " + line)

    if not offensive_enabled():
        m.say("")
        m.say("  offensive mode is OFF. To use it, start DORY with DORY_OFFENSIVE=1")
        m.say("  and only against systems you are authorized to attack.")
        return

    would = plan(Facts(items), docker_offensive_tools(force=True))
    m.say("")
    m.say(m.paint(RED, "  >>> OFFENSIVE MODE available <<<"))
    if would:
        m.say("  on your confirmation, DORY would run (inside an isolated container):")
        for name, reason in would:
            m.say(f"    - {name}: {reason}")
    else:
        m.say("  recon didn't surface an obvious offensive target; you can still confirm.")
    m.say("")
    m.say("  confirming AUTHORIZES these tools against this target for this run")
    m.say("  (it takes the place of the scope file). DORY attacks nothing without it.")
    if not m.confirm(f"start OFFENSIVE mode against {target}? (authorized systems only)"):
        m.say("  ok, staying in recon. nothing was attacked.")
        return
    _launch_offensive(m, target, items)


def _launch_offensive(m: Menu, target: str, recon_evidence) -> None:
    """Picks the isolation, authorizes the confirmed target, and runs the
    offensive agent. Prefers the Docker container (started by DORY itself);
    falls back to a local sandbox; refuses if there is neither."""
    from .offensive import docker, guard
    from .offensive.brain import OffensiveBrain
    from .offensive.catalog import docker_offensive_tools, offensive_tools
    from .sandbox import available_backend

    st = docker.engine_ready()
    if st.ready:
        m.say(m.paint(RED, "  starting the offensive container (Docker)..."))
        ok, why = docker.ensure_image(log=m.say)
        if not ok:
            m.say(m.paint(RED, f"  could not prepare the container: {why}"))
            m.say("  nothing was attacked (no isolated environment).")
            return
        m.say(m.paint(GREEN, f"  {why}"))
        tools = docker_offensive_tools(force=True)
    elif available_backend() != "none":
        m.say(f"  Docker isn't available ({st.reason})")
        m.say("  this machine has a local sandbox, so DORY runs the attack there instead.")
        tools = offensive_tools(force=True)
    else:
        m.say(m.paint(RED, f"  can't start the offensive run: {st.reason}"))
        m.say("  DORY won't attack outside an isolated environment. Install and start")
        m.say("  Docker Desktop (or run DORY on Linux), then scan again and confirm.")
        return

    # the button: authorize exactly this target, for this run only
    guard.authorize_session([target])
    objective = "Offensive checks on the confirmed target"
    store = _store(objective, target)
    try:
        _run_agent(m, OffensiveBrain(recon_evidence), tools, objective, target,
                   store, offensive=True)
    finally:
        guard.clear_session_scope()


def _azione_regole(m: Menu) -> None:
    from .brain.dory_brain import DoryBrain
    from .tools.catalog import default_tools

    target = m.ask_target()
    if not target:
        return
    objective = "Basic reconnaissance of the target"
    store = _store(objective, target)
    _run_agent(m, DoryBrain(), default_tools(), objective, target, store)


def _azione_llm(m: Menu) -> None:
    from .brain.llm_brain import LLMBrain
    from .llm import LLMError
    from .tools.catalog import default_tools

    m.say("  leave empty to use the current config (env / dory-llm.json).")
    provider = m.ask("  provider (e.g. ollama, lmstudio, anthropic, openai): ") or None
    model = m.ask("  model: ") or None
    try:
        brain = LLMBrain(provider=provider, model=model)
    except LLMError as e:
        m.say(m.paint(RED, f"  invalid LLM config: {e}"))
        return
    target = m.ask_target()
    if not target:
        return
    objective = ("Reconnaissance of the target: technologies, exposed services "
                 "and things worth a closer look")
    store = _store(objective, target)
    try:
        _run_agent(m, brain, _installed(default_tools()), objective, target, store)
    except LLMError as e:
        m.say(m.paint(RED, f"  the LLM is not answering: {e}"))
        m.say("  try option [7] first.")


def _azione_elenco(m: Menu) -> None:
    from .tools.catalog import default_tools

    tools = default_tools()
    pronti = _installed(tools)
    for n in sorted(tools):
        mark = m.paint(GREEN, "[ok]") if n in pronti else m.paint(DIM, "[--]")
        m.say(f"  {mark} {n}")
    m.say(f"\n  {len(pronti)} installed out of {len(tools)} in the catalog.")


def _azione_providers(m: Menu) -> None:
    from .llm import PROVIDERS

    for p in PROVIDERS.values():
        chiave = p.key_env or "no key"
        m.say(f"  {p.name:<11} {p.kind:<9} {chiave:<20} {p.note}")


def _azione_check_llm(m: Menu) -> None:
    from .llm import LLMError, make_client

    provider = m.ask("  provider [enter = current config]: ") or None
    model = m.ask("  model [enter = default]: ") or None
    try:
        kw = {k: v for k, v in (("provider", provider), ("model", model)) if v}
        client = make_client(**kw)
        m.say(f"  trying {client.describe()} ...")
        reply = client.chat("Reply with the single word: OK", "Are you reachable?")
    except LLMError as e:
        m.say(m.paint(RED, f"  error: {e}"))
        return
    m.say(f"  reply: {reply.strip()[:200]}")
    m.say(m.paint(GREEN, "  connection OK."))


def _azione_report(m: Menu) -> None:
    from .db import list_runs
    from .report import generate_from_db

    if not os.path.exists(DB_PATH):
        m.say(f"  no {DB_PATH} database here: do a run first (options 1-2).")
        return
    runs = list_runs(DB_PATH)
    if not runs:
        m.say("  the database is empty: do a run first.")
        return
    run_id = runs[0]["run_id"]
    out = f"report-{run_id}.md"
    path = generate_from_db(DB_PATH, run_id, out_path=out)
    m.say(f"  report of run {run_id} saved to {path or out}")


def _azione_web(m: Menu) -> None:
    from .web.server import serve

    m.say("  the dashboard only listens on this machine. Ctrl+C to go back to the menu.")
    if not m.confirm("start the dashboard on http://127.0.0.1:8787?"):
        return
    serve(db_path=DB_PATH, host="127.0.0.1", port=8787)


def _azione_esci(m: Menu) -> None:
    raise _Esci()


# -------------------------------------------------------------------- main
def interactive_allowed() -> bool:
    if os.environ.get("DORY_NO_MENU", "").strip() not in ("", "0"):
        return False
    for s in (sys.stdin, sys.stdout):
        if not hasattr(s, "isatty") or not s.isatty():
            return False
    return True


def main(argv: Optional[list[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    show_banner()
    if "--help" in args or "-h" in args or not interactive_allowed():
        print(COMANDI)
        return 0
    from .hud import hud_supported
    menu = Menu(color=_use_color(sys.stdout),
                unicode=_can_encode("┌─│└┘┐", sys.stdout),
                hud=hud_supported() and "--no-hud" not in args,
                sound="--mute" not in args)
    try:
        menu.loop()
    except (_Esci, KeyboardInterrupt):
        pass
    print("\n  bye, see you next time. [authorized systems only]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
