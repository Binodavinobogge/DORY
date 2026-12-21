"""python -m dory  ->  banner + menu interattivo.

Da terminale appare un menu numerato: scrivi il numero e premi invio.
Se l'input non e' un terminale (script, CI, pipe) oppure con DORY_NO_MENU=1
stampa solo il banner e l'elenco dei comandi, come prima, e finisce.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from .banner import CYAN, DIM, GREEN, RED, RESET, _can_encode, _use_color, show_banner

COMANDI = """\
  comandi utili:
    python examples/run_agent.py <url>          agente col cervello finto (offline)
    python examples/run_agent_rules.py <host>   agente a regole
    python examples/run_agent_llm.py <host>     agente con un LLM vero
    python examples/run_tool.py <tool> <host>   un solo strumento
    python -m dory.llm providers                fornitori LLM supportati
    python -m dory.web --db dory.db             dashboard locale delle run

  python -m dory da terminale apre il menu interattivo (DORY_NO_MENU=1 per non aprirlo).
  DORY_NO_BANNER=1 per nascondere il banner, NO_COLOR=1 per togliere i colori.
"""

DB_PATH = "dory.db"

# bersaglio: host, IP o URL. niente spazi ne' caratteri da shell.
_TARGET_RE = re.compile(r"^[A-Za-z0-9._:/\-\[\]%?=&#~@+]{1,300}$")


class _Esci(Exception):
    """L'utente vuole chiudere DORY (0, 'q', Ctrl+D)."""


def valid_target(text: str) -> bool:
    """True se sembra un host / IP / URL ragionevole."""
    t = text.strip()
    if not t or not _TARGET_RE.match(t):
        return False
    return any(c.isalnum() for c in t)


@dataclass
class Voce:
    key: str
    label: str
    action: Callable[["Menu"], None]


class Menu:
    """Menu numerato. input/output si possono sostituire (cosi' si testa)."""

    def __init__(self, input_fn: Callable[[str], str] = input,
                 out: Optional[Callable[[str], None]] = None,
                 color: bool = False, unicode: bool = True) -> None:
        self._input = input_fn
        self._out = out or (lambda s: print(s, flush=True))
        self.color = color
        self.unicode = unicode  # False: cornice tutta ASCII (vecchie console)
        self.voci = [
            Voce("1", "agente col cervello finto  (offline, gratis)", _azione_fake),
            Voce("2", "agente a regole            (gratis, piu' strumenti)", _azione_regole),
            Voce("3", "agente con un LLM vero     (scegli il modello)", _azione_llm),
            Voce("4", "un solo strumento", _azione_strumento),
            Voce("5", "elenco strumenti           (quali sono installati)", _azione_elenco),
            Voce("6", "fornitori LLM supportati", _azione_providers),
            Voce("7", "prova il collegamento all'LLM", _azione_check_llm),
            Voce("8", "report dell'ultima run     (dal database)", _azione_report),
            Voce("9", "dashboard web              (solo locale)", _azione_web),
            Voce("0", "esci", _azione_esci),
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
        return self.ask(f"  {question} [s/N] ").lower() in ("s", "si", "sì", "y", "yes")

    def ask_target(self, hint: str = "es. scanme.nmap.org") -> Optional[str]:
        """Chiede il bersaglio e la conferma di autorizzazione. None = annullato."""
        for _ in range(3):
            t = self.ask(f"  bersaglio ({hint}, invio per annullare): ")
            if not t:
                self.say("  annullato.")
                return None
            if valid_target(t):
                break
            self.say(self.paint(RED, "  bersaglio non valido: usa un host, un IP o un URL, senza spazi."))
        else:
            self.say("  troppi tentativi, torno al menu.")
            return None
        if not self.confirm(f"sei AUTORIZZATO a testare {t}?"):
            self.say("  ok, non faccio niente.")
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
        """Esegue una scelta. Ctrl+C durante un'azione riporta al menu."""
        choice = choice.strip().lower()
        if choice in ("q", "quit", "exit", "esci"):
            choice = "0"
        voce = next((v for v in self.voci if v.key == choice), None)
        if voce is None:
            self.say(self.paint(RED, f"  scelta '{choice}' non valida: scrivi un numero da 0 a 9."))
            return
        try:
            voce.action(self)
        except _Esci:
            raise
        except KeyboardInterrupt:
            self.say("\n  interrotto, torno al menu.")
        except Exception as e:  # un'azione rotta non deve chiudere DORY
            self.say(self.paint(RED, f"  errore: {e}"))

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
                    self.ask(self.paint(DIM, "  (invio per tornare al menu) "))
                except KeyboardInterrupt:
                    raise _Esci()


# ------------------------------------------------------------------ azioni
def _store(objective: str, target: str):
    from .db import SqliteEvidenceStore
    return SqliteEvidenceStore(db_path=DB_PATH, objective=objective, target=target)


def _installed(tools: dict) -> dict:
    return {n: t for n, t in tools.items()
            if not getattr(t, "binary", None) or shutil.which(t.binary)}


def _fine_run(m: Menu, store) -> None:
    m.say(f"\n  prove salvate in {DB_PATH} (run {store.run_id})")
    m.say("  guardale con la voce [9] oppure il report con la [8].")


def _azione_fake(m: Menu) -> None:
    from .agent import Agent
    from .brain.fake_brain import FakeBrain
    from .tools.web_recon import WebReconTool

    target = m.ask_target("es. https://example.com")
    if not target:
        return
    objective = "Scopri le tecnologie del sito"
    store = _store(objective, target)
    agent = Agent(FakeBrain(), {"web_recon": WebReconTool()}, store, log=m.say)
    m.say(agent.run(objective=objective, target=target))
    _fine_run(m, store)


def _azione_regole(m: Menu) -> None:
    from .agent import Agent
    from .brain.rule_brain import RuleBrain
    from .tools.catalog import default_tools

    target = m.ask_target()
    if not target:
        return
    objective = "Ricognizione di base del bersaglio"
    store = _store(objective, target)
    agent = Agent(RuleBrain(), default_tools(), store, log=m.say)
    m.say(agent.run(objective=objective, target=target))
    _fine_run(m, store)


def _azione_llm(m: Menu) -> None:
    from .agent import Agent
    from .brain.llm_brain import LLMBrain
    from .llm import LLMError
    from .tools.catalog import default_tools

    m.say("  lascia vuoto per usare la configurazione attuale (env / dory-llm.json).")
    provider = m.ask("  fornitore (es. ollama, lmstudio, anthropic, openai): ") or None
    model = m.ask("  modello: ") or None
    try:
        brain = LLMBrain(provider=provider, model=model)
    except LLMError as e:
        m.say(m.paint(RED, f"  configurazione LLM non valida: {e}"))
        return
    target = m.ask_target()
    if not target:
        return
    objective = ("Ricognizione del bersaglio: tecnologie, servizi esposti "
                 "e punti da approfondire")
    store = _store(objective, target)
    agent = Agent(brain, _installed(default_tools()), store, log=m.say)
    try:
        m.say(agent.run(objective=objective, target=target))
    except LLMError as e:
        m.say(m.paint(RED, f"  l'LLM non risponde: {e}"))
        m.say("  prova prima la voce [7].")
        return
    _fine_run(m, store)


def _azione_strumento(m: Menu) -> None:
    from .tools.catalog import default_tools

    tools = default_tools()
    nomi = sorted(tools)
    m.say("  strumenti: " + ", ".join(nomi))
    name = m.ask("  quale strumento? ")
    if not name:
        return
    if name not in tools:
        m.say(m.paint(RED, f"  '{name}' non e' nel catalogo."))
        return
    tool = tools[name]
    if getattr(tool, "binary", None) and not shutil.which(tool.binary):
        m.say(m.paint(RED, f"  '{tool.binary}' non e' installato su questo PC."))
        return
    params = {}
    for p, desc in (tool.param_help() or {}).items():
        v = m.ask(f"  {p} ({desc}) [invio = default]: ")
        if v:
            params[p] = v
    target = m.ask_target()
    if not target:
        return
    store = _store(f"strumento singolo: {name}", target)
    m.say(f"  eseguo {name} su {target} ...")
    result = tool.run(target, **params)
    store.record(name, target, result, params)
    m.say(f"  esito: {result.status}")
    m.say(f"  {result.summary}")
    out = (result.data or {}).get("stdout")
    if out:
        m.say(out.strip()[:3000])
    if result.error:
        m.say(m.paint(RED, f"  errore: {result.error}"))
    _fine_run(m, store)


def _azione_elenco(m: Menu) -> None:
    from .tools.catalog import default_tools

    tools = default_tools()
    pronti = _installed(tools)
    for n in sorted(tools):
        mark = m.paint(GREEN, "[ok]") if n in pronti else m.paint(DIM, "[--]")
        m.say(f"  {mark} {n}")
    m.say(f"\n  {len(pronti)} installati su {len(tools)} nel catalogo.")


def _azione_providers(m: Menu) -> None:
    from .llm import PROVIDERS

    for p in PROVIDERS.values():
        chiave = p.key_env or "nessuna chiave"
        m.say(f"  {p.name:<11} {p.kind:<9} {chiave:<20} {p.note}")


def _azione_check_llm(m: Menu) -> None:
    from .llm import LLMError, make_client

    provider = m.ask("  fornitore [invio = config attuale]: ") or None
    model = m.ask("  modello [invio = default]: ") or None
    try:
        kw = {k: v for k, v in (("provider", provider), ("model", model)) if v}
        client = make_client(**kw)
        m.say(f"  provo {client.describe()} ...")
        reply = client.chat("Rispondi solo con la parola: OK", "Sei raggiungibile?")
    except LLMError as e:
        m.say(m.paint(RED, f"  errore: {e}"))
        return
    m.say(f"  risposta: {reply.strip()[:200]}")
    m.say(m.paint(GREEN, "  collegamento OK."))


def _azione_report(m: Menu) -> None:
    from .db import list_runs
    from .report import generate_from_db

    if not os.path.exists(DB_PATH):
        m.say(f"  nessun database {DB_PATH} qui: fai prima una run (voci 1-4).")
        return
    runs = list_runs(DB_PATH)
    if not runs:
        m.say("  il database e' vuoto: fai prima una run.")
        return
    run_id = runs[0]["run_id"]
    out = f"report-{run_id}.md"
    path = generate_from_db(DB_PATH, run_id, out_path=out)
    m.say(f"  report della run {run_id} salvato in {path or out}")


def _azione_web(m: Menu) -> None:
    from .web.server import serve

    m.say("  la dashboard ascolta solo su questo PC. Ctrl+C per tornare al menu.")
    if not m.confirm("avvio la dashboard su http://127.0.0.1:8787 ?"):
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
    menu = Menu(color=_use_color(sys.stdout),
                unicode=_can_encode("┌─│└┘┐", sys.stdout))
    try:
        menu.loop()
    except (_Esci, KeyboardInterrupt):
        pass
    print("\n  ciao, alla prossima. [solo su sistemi autorizzati]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
