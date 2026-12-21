"""EVIDENCE database (SQLite) - an alternative to the JSONL files.

So far each run saved its evidence in `evidence/<run>/evidence.jsonl`: great for
inspecting by hand, but awkward to query ("give me every run on X", "how many
failed pieces of evidence?") and to share between several agents working in
parallel.

This module puts the same evidence in a SQLite database (bundled with Python,
no dependency). `SqliteEvidenceStore` has the SAME interface as `EvidenceStore`
(`record`, `items`, `report`), so the agent doesn't change: it just gets this
store instead of the other one.

Two tables:
  - `runs`     one row per session (objective, target, start/end, conclusion);
  - `evidence` one row per piece of evidence, linked to the run.

It's safe with several agents in parallel too: WAL mode + a small lock + one
connection per operation.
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
    """Opens the database (creating it if missing) with robust settings."""
    directory = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")       # several agents can write
    conn.execute("PRAGMA busy_timeout=30000;")     # wait instead of failing
    conn.executescript(SCHEMA)
    return conn


class SqliteEvidenceStore:
    """Collects a run's evidence and saves it in SQLite.

    Same interface as EvidenceStore: `record(...)`, `.items`, `.report()`.
    Plus: it records the run's metadata and lets you save the conclusion.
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
        """Turns a tool result into evidence and saves it."""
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
        """Saves the final conclusion and the run's finish time."""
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
        """Short text report (same format as the JSONL EvidenceStore)."""
        lines = [f"# DORY report - run {self.run_id}", "",
                 f"Evidence collected: {len(self.items)}", ""]
        for ev in self.items:
            mark = "[OK]" if ev.status == "ok" else "[XX]"
            lines.append(f"{mark} [{ev.timestamp}] {ev.tool} -> {ev.target}")
            lines.append(f"    {ev.summary}")
            if ev.error:
                lines.append(f"    error: {ev.error}")
        return "\n".join(lines)


# ----------------------- reading / querying -----------------------

def list_runs(db_path: str) -> list[dict[str, Any]]:
    """Lists the runs (most recent first) with the evidence counts."""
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
    """Reads a run's evidence as dicts (params/data already deserialized).

    The format matches what's read from the JSONL files, so the same report
    generator (`report.build_markdown`) works identically.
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
    """Imports an old JSONL run (`evidence/<run>/evidence.jsonl`) into the database."""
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
