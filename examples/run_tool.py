"""Esegue UN singolo strumento del catalogo e ne mostra il risultato.

Serve quando il "cervello" (una persona, o Claude in chat) guida DORY a mano:
il cervello dice quale strumento usare, tu lo lanci qui, incolli il risultato,
e il cervello decide la mossa dopo.

Uso:
    python examples/run_tool.py <strumento> <bersaglio> [parametro=valore ...]
Esempi:
    python examples/run_tool.py web_recon scanme.nmap.org
    python examples/run_tool.py nmap scanme.nmap.org profile=service

ATTENZIONE: usa SOLO su bersagli autorizzati (tuoi, lab, scanme.nmap.org).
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
        print("Uso: python examples/run_tool.py <strumento> <bersaglio> [parametro=valore ...]")
        print("Strumenti:", ", ".join(default_tools()))
        raise SystemExit(1)

    name, target = sys.argv[1], sys.argv[2]
    params = {}
    for arg in sys.argv[3:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            params[k] = v

    tools = default_tools()
    if name not in tools:
        print(f"Strumento '{name}' non nel catalogo. Disponibili: {', '.join(tools)}")
        raise SystemExit(1)

    tool = tools[name]
    store = EvidenceStore()
    print(f"[DORY] eseguo '{name}' su {target} (params={params or '{}'}) ...\n")
    result = tool.run(target, **params)
    ev = store.record(name, target, result, params)

    print(f"ESITO: {result.status}")
    print(f"RIASSUNTO: {result.summary}\n")
    d = result.data or {}
    if d.get("stdout"):
        print("--- OUTPUT ---")
        print(d["stdout"].strip()[:4000])
    elif d.get("technologies") is not None:
        print("--- DETTAGLI ---")
        print("status_code:", d.get("status_code"))
        print("title:", d.get("title"))
        print("technologies:", d.get("technologies"))
    if result.error:
        print("ERRORE:", result.error)
    print(f"\n[DORY] prova salvata in: {store.path} (id {ev.id})")


if __name__ == "__main__":
    main()
