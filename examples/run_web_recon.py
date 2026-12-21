"""Prova lo strumento di ricognizione web DA SOLO, senza LLM.

Mostra il ciclo minimo di DORY: esegui uno strumento -> salva la prova ->
stampa un report.

Uso:
    python examples/run_web_recon.py https://example.com

ATTENZIONE: usa SOLO su bersagli che sei autorizzato a testare.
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
        print("Uso: python examples/run_web_recon.py <url-o-dominio>")
        raise SystemExit(1)
    target = sys.argv[1]

    tool = WebReconTool()
    store = EvidenceStore()

    print(f"[DORY] eseguo '{tool.name}' su {target} ...")
    result = tool.run(target)
    ev = store.record(tool.name, target, result)
    print(f"[DORY] prova salvata: {ev.id} (status: {ev.status})")
    print()
    print(store.report())
    print()
    print(f"[DORY] prove su disco: {store.path}")


if __name__ == "__main__":
    main()
