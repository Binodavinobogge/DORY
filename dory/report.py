"""Generates a readable (Markdown) report from a saved run of evidence.

The EvidenceStore saves each piece of evidence in `evidence/<run>/evidence.jsonl`
(one per line). This module reads that file back and turns it into a tidy,
readable report: a summary up top, then the detail of each piece. That way the
agent's work becomes a document you can re-read, attach or share.

Python standard library only.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any


def _latest_run(base_dir: str = "evidence") -> str | None:
    """Finds the folder of the most recent run inside base_dir."""
    if not os.path.isdir(base_dir):
        return None
    runs = [
        d for d in os.listdir(base_dir)
        if os.path.exists(os.path.join(base_dir, d, "evidence.jsonl"))
    ]
    return os.path.join(base_dir, sorted(runs)[-1]) if runs else None


def load_run(run_dir: str) -> list[dict[str, Any]]:
    """Reads all the evidence (one JSON line each) of a run."""
    path = os.path.join(run_dir, "evidence.jsonl")
    items: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _excerpt(data: Any, n: int = 12) -> str:
    """Pulls a short excerpt of the raw output, if any."""
    if not isinstance(data, dict):
        return ""
    if data.get("stdout"):
        lines = [ln for ln in str(data["stdout"]).splitlines() if ln.strip()][:n]
        return "\n".join(lines)
    # known keys of the Python tools (web_recon, tls_info, http_paths...)
    known = ["status_code", "title", "technologies", "tls_version",
             "issuer", "not_after", "san", "found_200", "results"]
    parts = [f"{k}: {data[k]}" for k in known if data.get(k)]
    return "\n".join(parts)


def build_markdown(run_id: str, items: list[dict[str, Any]]) -> str:
    """Builds the report's Markdown text."""
    total = len(items)
    ok = sum(1 for e in items if e.get("status") == "ok")
    err = total - ok
    targets = sorted({e.get("target", "") for e in items if e.get("target")})
    tools = sorted({e.get("tool", "") for e in items if e.get("tool")})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    out: list[str] = []
    out.append(f"# DORY report — run `{run_id}`")
    out.append("")
    out.append(f"> Generated on {now} · DORY · authorized testing only.")
    out.append("")
    out.append("## Summary")
    out.append("")
    out.append(f"- **Target(s):** {', '.join(targets) or 'n/a'}")
    out.append(f"- **Evidence collected:** {total} (OK: {ok}, errors: {err})")
    out.append(f"- **Tools used:** {', '.join(tools) or 'n/a'}")
    out.append("")
    out.append("| # | Result | Tool | Target | Summary |")
    out.append("|---|:-----:|-----------|-----------|-----------|")
    for i, e in enumerate(items, 1):
        result = "OK" if e.get("status") == "ok" else "ERR"
        summ = (e.get("summary", "") or "").replace("|", "\\|")[:90]
        out.append(f"| {i} | {result} | {e.get('tool','')} | {e.get('target','')} | {summ} |")
    out.append("")
    out.append("## Evidence detail")
    out.append("")
    for i, e in enumerate(items, 1):
        result = "OK" if e.get("status") == "ok" else "ERROR"
        out.append(f"### {i}. {e.get('tool','')} → {e.get('target','')} ({result})")
        out.append("")
        out.append(f"- **When:** {e.get('timestamp','')}")
        if e.get("params"):
            out.append(f"- **Params:** `{e['params']}`")
        out.append(f"- **Summary:** {e.get('summary','')}")
        if e.get("error"):
            out.append(f"- **Error:** {e['error']}")
        excerpt = _excerpt(e.get("data", {}))
        if excerpt:
            out.append("")
            out.append("```")
            out.append(excerpt)
            out.append("```")
        out.append("")
    out.append("---")
    out.append("_DORY — use only on systems you are authorized to test._")
    return "\n".join(out)


def build_markdown_from_db(db_path: str, run_id: str) -> str:
    """Builds the same Markdown report by reading evidence from the SQLite database."""
    from . import db  # local import: report.py stays usable even without db

    items = db.load_evidence(db_path, run_id)
    return build_markdown(run_id, items)


def generate_from_db(db_path: str, run_id: str, out_path: str | None = None) -> str:
    """Generates a run's report from the database and saves it. Returns the path."""
    markdown = build_markdown_from_db(db_path, run_id)
    out_path = out_path or f"report-{run_id}.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return out_path


def generate(run_dir: str | None = None, base_dir: str = "evidence",
             out_name: str = "report.md") -> str:
    """Generates the report and saves it inside the run folder. Returns the path.

    If run_dir is None, uses the most recent run in base_dir.
    """
    if run_dir is None:
        run_dir = _latest_run(base_dir)
        if run_dir is None:
            raise FileNotFoundError(f"No run found in '{base_dir}'")
    run_id = os.path.basename(run_dir.rstrip("/\\"))
    items = load_run(run_dir)
    markdown = build_markdown(run_id, items)
    out_path = os.path.join(run_dir, out_name)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return out_path
