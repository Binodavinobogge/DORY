"""Database delle PROVE (SQLite) — alternativa ai file JSONL.

Finora ogni run salvava le prove in `evidence/<run>/evidence.jsonl`: ottimo per
ispezionare a mano, ma scomodo da interrogare ("dammi tutte le run su X",
"quante prove in errore?") e da condividere fra piu' agenti che lavorano in
parallelo.

Questo modulo mette le stesse prove in un database SQLite (incluso in Python,
nessuna dipendenza). `SqliteEvidenceStore` ha la STESSA interfaccia di
`EvidenceStore` (`record`, `items`, `report`), quindi l'agente non cambia: gli
basta ricevere questo store al posto dell'altro.

Due tabelle:
  - `runs`     una riga per sessione (obiettivo, bersaglio, inizio/fine, conclusione);
  - `evidence` una riga per prova, collegata alla run.

E' sicuro anche con piu' agenti in parallelo: modalita' WAL + un piccolo lock +
una connessione per operazione.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from .evidence import Evidence, _now_iso
from .tools.base import ToolResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    objective   TEXT,
    target      TEXT,
    started_at  TEXT,
    finished_at TEXT,
    conclusion  TEXT
);
CREATE TABLE IF NOT EXISTS evidence (
    id         TEXT PRIMARY KEY,
    run_id     TEXT NOT NULL REFERENCES runs(run_id),
    tool       TEXT,
    target     TEXT,
    status     TEXT,
    summary    TEXT,
    params     TEXT,   -- JSON
    data       TEXT,   -- JSON
    error      TEXT,
    timestamp  TEXT
);
CREATE INDEX IF NOT EXISTS idx_evidence_run ON evidence(run_id);
"""


def connect(db_path: str) -> sqlite3.Connection:
    """Apre il database (lo crea se non esiste) con impostazioni robuste."""
    directory = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")       # piu' agenti possono scrivere
    conn.execute("PRAGMA busy_timeout=30000;")     # aspetta invece di fallire
    conn.executescript(SCHEMA)
    return conn


class SqliteEvidenceStore:
    """Raccoglie le prove di una run e le salva in SQLite.

    Interfaccia identica a EvidenceStore: `record(...)`, `.items`, `.report()`.
    In piu': registra i metadati della run e permette di salvare la conclusione.
    """

    def __init__(self, db_path: str = "dory.db", run_id: str | None = None,
                 objective: str = "", target: str = ""):
        self.db_path = db_path
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        self.objective = objective
        self.target = target
        self.items: list[Evidence] = []
        self._lock = threading.Lock()
        with self._lock:
            conn = connect(self.db_path)
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO runs(run_id, objective, target, started_at) "
                    "VALUES (?, ?, ?, ?)",
                    (self.run_id, objective, target, _now_iso()),
                )
                conn.commit()
            finally:
                conn.close()

    def record(self, tool: str, target: str, result: ToolResult,
               params: dict[str, Any] | None = None) -> Evidence:
        """Trasforma il risultato di uno strumento in una prova e la salva."""
        ev = Evidence(
            tool=tool, target=target, status=result.status,
            summary=result.summary, params=params or {},
            data=result.data, error=result.error,
        )
        self.items.append(ev)
        with self._lock:
            conn = connect(self.db_path)
            try:
                conn.execute(
                    "INSERT INTO evidence(id, run_id, tool, target, status, summary, "
                    "params, data, error, timestamp) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (ev.id, self.run_id, ev.tool, ev.target, ev.status, ev.summary,
                     json.dumps(ev.params, ensure_ascii=False),
                     json.dumps(ev.data, ensure_ascii=False),
                     ev.error, ev.timestamp),
                )
                conn.commit()
            finally:
                conn.close()
        return ev

    def set_conclusion(self, conclusion: str) -> None:
        """Salva la conclusione finale e l'ora di fine della run."""
        with self._lock:
            conn = connect(self.db_path)
            try:
                conn.execute(
                    "UPDATE runs SET conclusion = ?, finished_at = ? WHERE run_id = ?",
                    (conclusion, _now_iso(), self.run_id),
                )
                conn.commit()
            finally:
                conn.close()

    def report(self) -> str:
        """Mini-report testuale (stesso formato dell'EvidenceStore JSONL)."""
        lines = [f"# Report DORY - run {self.run_id}", "",
                 f"Prove raccolte: {len(self.items)}", ""]
        for ev in self.items:
            mark = "[OK]" if ev.status == "ok" else "[XX]"
            lines.append(f"{mark} [{ev.timestamp}] {ev.tool} -> {ev.target}")
            lines.append(f"    {ev.summary}")
            if ev.error:
                lines.append(f"    errore: {ev.error}")
        return "\n".join(lines)


# ----------------------- lettura / interrogazione -----------------------

def list_runs(db_path: str) -> list[dict[str, Any]]:
    """Elenca le run (piu' recenti prima) con il conteggio delle prove."""
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT r.*, "
            "  (SELECT COUNT(*) FROM evidence e WHERE e.run_id = r.run_id) AS n_evidence, "
            "  (SELECT COUNT(*) FROM evidence e WHERE e.run_id = r.run_id AND e.status='ok') AS n_ok "
            "FROM runs r ORDER BY r.started_at DESC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_run(db_path: str, run_id: str) -> dict[str, Any] | None:
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def load_evidence(db_path: str, run_id: str) -> list[dict[str, Any]]:
    """Legge le prove di una run come dizionari (params/data gia' deserializzati).

    Il formato combacia con quello letto dai file JSONL, cosi' lo stesso
    generatore di report (`report.build_markdown`) funziona identico.
    """
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM evidence WHERE run_id = ? ORDER BY timestamp", (run_id,)
        ).fetchall()
    finally:
        conn.close()
    items: list[dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        d["params"] = json.loads(d.get("params") or "{}")
        d["data"] = json.loads(d.get("data") or "{}")
        items.append(d)
    return items


def import_jsonl(db_path: str, run_dir: str) -> str:
    """Importa una vecchia run JSONL (`evidence/<run>/evidence.jsonl`) nel database."""
    run_id = os.path.basename(run_dir.rstrip("/\\"))
    path = os.path.join(run_dir, "evidence.jsonl")
    conn = connect(db_path)
    try:
        target = ""
        conn.execute("INSERT OR IGNORE INTO runs(run_id, started_at) VALUES (?, ?)",
                     (run_id, _now_iso()))
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                e = json.loads(line)
                target = target or e.get("target", "")
                conn.execute(
                    "INSERT OR REPLACE INTO evidence(id, run_id, tool, target, status, "
                    "summary, params, data, error, timestamp) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (e.get("id"), run_id, e.get("tool"), e.get("target"),
                     e.get("status"), e.get("summary"),
                     json.dumps(e.get("params", {}), ensure_ascii=False),
                     json.dumps(e.get("data", {}), ensure_ascii=False),
                     e.get("error"), e.get("timestamp")),
                )
        conn.execute("UPDATE runs SET target = ? WHERE run_id = ? AND (target IS NULL OR target='')",
                     (target, run_id))
        conn.commit()
    finally:
        conn.close()
    return run_id
