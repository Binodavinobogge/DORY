"""Genera un report leggibile (Markdown) da una run di prove salvate.

L'EvidenceStore salva ogni prova in `evidence/<run>/evidence.jsonl` (una prova
per riga). Questo modulo rilegge quel file e lo trasforma in un report ordinato
e leggibile: sintesi in alto, poi il dettaglio di ogni prova. Cosi' il lavoro
dell'agente diventa un documento che puoi rileggere, allegare o condividere.

Solo libreria standard Python.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any


def _latest_run(base_dir: str = "evidence") -> str | None:
    """Trova la cartella della run piu' recente dentro base_dir."""
    if not os.path.isdir(base_dir):
        return None
    runs = [
        d for d in os.listdir(base_dir)
        if os.path.exists(os.path.join(base_dir, d, "evidence.jsonl"))
    ]
    return os.path.join(base_dir, sorted(runs)[-1]) if runs else None


def load_run(run_dir: str) -> list[dict[str, Any]]:
    """Legge tutte le prove (una per riga JSON) di una run."""
    path = os.path.join(run_dir, "evidence.jsonl")
    items: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _excerpt(data: Any, n: int = 12) -> str:
    """Estrae un breve estratto dell'output grezzo, se c'e'."""
    if not isinstance(data, dict):
        return ""
    if data.get("stdout"):
        lines = [ln for ln in str(data["stdout"]).splitlines() if ln.strip()][:n]
        return "\n".join(lines)
    # chiavi note degli strumenti Python (web_recon, tls_info, http_paths...)
    known = ["status_code", "title", "technologies", "tls_version",
             "issuer", "not_after", "san", "found_200", "results"]
    parts = [f"{k}: {data[k]}" for k in known if data.get(k)]
    return "\n".join(parts)


def build_markdown(run_id: str, items: list[dict[str, Any]]) -> str:
    """Costruisce il testo Markdown del report."""
    total = len(items)
    ok = sum(1 for e in items if e.get("status") == "ok")
    err = total - ok
    targets = sorted({e.get("target", "") for e in items if e.get("target")})
    tools = sorted({e.get("tool", "") for e in items if e.get("tool")})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    out: list[str] = []
    out.append(f"# Report DORY — run `{run_id}`")
    out.append("")
    out.append(f"> Generato il {now} · DORY · solo per test autorizzati.")
    out.append("")
    out.append("## Sintesi")
    out.append("")
    out.append(f"- **Bersaglio/i:** {', '.join(targets) or 'n/d'}")
    out.append(f"- **Prove raccolte:** {total} (OK: {ok}, errori: {err})")
    out.append(f"- **Strumenti usati:** {', '.join(tools) or 'n/d'}")
    out.append("")
    out.append("| # | Esito | Strumento | Bersaglio | Riassunto |")
    out.append("|---|:-----:|-----------|-----------|-----------|")
    for i, e in enumerate(items, 1):
        esito = "OK" if e.get("status") == "ok" else "ERR"
        summ = (e.get("summary", "") or "").replace("|", "\\|")[:90]
        out.append(f"| {i} | {esito} | {e.get('tool','')} | {e.get('target','')} | {summ} |")
    out.append("")
    out.append("## Dettaglio delle prove")
    out.append("")
    for i, e in enumerate(items, 1):
        esito = "OK" if e.get("status") == "ok" else "ERRORE"
        out.append(f"### {i}. {e.get('tool','')} → {e.get('target','')} ({esito})")
        out.append("")
        out.append(f"- **Quando:** {e.get('timestamp','')}")
        if e.get("params"):
            out.append(f"- **Parametri:** `{e['params']}`")
        out.append(f"- **Riassunto:** {e.get('summary','')}")
        if e.get("error"):
            out.append(f"- **Errore:** {e['error']}")
        excerpt = _excerpt(e.get("data", {}))
        if excerpt:
            out.append("")
            out.append("```")
            out.append(excerpt)
            out.append("```")
        out.append("")
    out.append("---")
    out.append("_DORY — uso consentito solo su sistemi di cui hai l'autorizzazione._")
    return "\n".join(out)


def build_markdown_from_db(db_path: str, run_id: str) -> str:
    """Costruisce lo stesso report Markdown leggendo le prove dal database SQLite."""
    from . import db  # import locale: report.py resta usabile anche senza db

    items = db.load_evidence(db_path, run_id)
    return build_markdown(run_id, items)


def generate_from_db(db_path: str, run_id: str, out_path: str | None = None) -> str:
    """Genera il report di una run dal database e lo salva. Ritorna il percorso."""
    markdown = build_markdown_from_db(db_path, run_id)
    out_path = out_path or f"report-{run_id}.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return out_path


def generate(run_dir: str | None = None, base_dir: str = "evidence",
             out_name: str = "report.md") -> str:
    """Genera il report e lo salva dentro la cartella della run. Ritorna il percorso.

    Se run_dir e' None, usa la run piu' recente in base_dir.
    """
    if run_dir is None:
        run_dir = _latest_run(base_dir)
        if run_dir is None:
            raise FileNotFoundError(f"Nessuna run trovata in '{base_dir}'")
    run_id = os.path.basename(run_dir.rstrip("/\\"))
    items = load_run(run_dir)
    markdown = build_markdown(run_id, items)
    out_path = os.path.join(run_dir, out_name)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return out_path
