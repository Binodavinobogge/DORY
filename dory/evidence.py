"""Salvataggio delle PROVE (evidence).

Il cuore di un framework di pentest serio non e' "l'LLM che dice qualcosa":
e' la PROVA. Ogni azione reale lascia una traccia verificabile: cosa e' stato
fatto, su cosa, quando, e qual e' stato l'output grezzo.
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from .tools.base import ToolResult


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Evidence:
    """Una singola prova: un'azione reale e il suo esito."""

    tool: str
    target: str
    status: str
    summary: str
    params: dict[str, Any] = field(default_factory=dict)
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=_now_iso)


class EvidenceStore:
    """Raccoglie le prove di una sessione e le salva su disco.

    Ogni "run" ha una cartella dentro base_dir con un file evidence.jsonl:
    una prova per riga in JSON. Semplice, ispezionabile a mano, facile da
    trasformare in report.
    """

    def __init__(self, base_dir: str = "evidence", run_id: str | None = None):
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.run_dir = os.path.join(base_dir, self.run_id)
        os.makedirs(self.run_dir, exist_ok=True)
        self.path = os.path.join(self.run_dir, "evidence.jsonl")
        self.items: list[Evidence] = []

    def record(self, tool: str, target: str, result: ToolResult,
               params: dict[str, Any] | None = None) -> Evidence:
        """Trasforma il risultato di uno strumento in una prova e la salva."""
        ev = Evidence(
            tool=tool, target=target, status=result.status,
            summary=result.summary, params=params or {},
            data=result.data, error=result.error,
        )
        self.items.append(ev)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(ev), ensure_ascii=False) + "\n")
        return ev

    def report(self) -> str:
        """Un mini-report leggibile di tutte le prove raccolte."""
        lines = [f"# Report DORY - run {self.run_id}", "",
                 f"Prove raccolte: {len(self.items)}", ""]
        for ev in self.items:
            mark = "[OK]" if ev.status == "ok" else "[XX]"
            lines.append(f"{mark} [{ev.timestamp}] {ev.tool} -> {ev.target}")
            lines.append(f"    {ev.summary}")
            if ev.error:
                lines.append(f"    errore: {ev.error}")
        return "\n".join(lines)
