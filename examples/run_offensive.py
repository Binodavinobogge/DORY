"""Dimostra i moduli OFFENSIVI: opt-in + scope + sandbox.

Uso consentito SOLO su sistemi di cui hai l'autorizzazione.

Questo esempio NON attacca nulla: mostra come funziona il "guardiano".
I moduli offensivi partono solo se:
  1. imposti la variabile d'ambiente  DORY_OFFENSIVE=1
  2. metti il bersaglio in un file di scope (default dory-scope.txt)

Prova:
    python examples/run_offensive.py                 # tutto bloccato (opt-in spento)
    DORY_OFFENSIVE=1 python examples/run_offensive.py   # bloccato: manca lo scope
    # crea dory-scope.txt con una riga 'localhost', poi:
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

    print(f"[DORY] opt-in offensivo attivo? {offensive_enabled()}")
    print(f"[DORY] sandbox disponibile: {available_backend()} "
          f"-> {describe_backend()}\n")

    auth = authorize(target)
    print(f"[DORY] autorizzazione su '{target}': "
          f"{'SI' if auth.allowed else 'NO'} - {auth.reason}\n")

    # elenco dei moduli offensivi (force=True solo per MOSTRARLI qui;
    # nell'uso reale compaiono solo con opt-in attivo)
    tools = _force(force=True)
    print(f"[DORY] moduli offensivi definiti: {', '.join(tools)}")
    print("[DORY] (nel catalogo normale compaiono solo con DORY_OFFENSIVE=1)\n")

    # proviamo a far partire un modulo: se non autorizzato, si rifiuta da solo
    tool = tools["sqlmap"]
    res = tool.run(target, profile="detect")
    print(f"[DORY] sqlmap -> stato={res.status}")
    print(f"        {res.summary}")


if __name__ == "__main__":
    main()
