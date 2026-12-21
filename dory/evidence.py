"""Saving EVIDENCE.

The heart of a serious pentest framework isn't "the LLM saying something":
it's the EVIDENCE. Every real action leaves a verifiable trace: what was
done, against what, when, and what the raw output was.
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
    """A single piece of evidence: one real action and its outcome."""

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
    """Collects a session's evidence and saves it to disk.

    Each "run" gets a folder inside base_dir with an evidence.jsonl file:
    one piece of evidence per line, as JSON. Simple, easy to inspect by hand,
    easy to turn into a report.
    """

    def __init__(self, base_dir: str = "evidence", run_id: str | None = None):
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.run_dir = os.path.join(base_dir, self.run_id)
        os.makedirs(self.run_dir, exist_ok=True)
        self.path = os.path.join(self.run_dir, "evidence.jsonl")
        self.items: list[Evidence] = []

    def record(self, tool: str, target: str, result: ToolResult,
               params: dict[str, Any] | None = None) -> Evidence:
        """Turns a tool result into evidence and saves it."""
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
        """A short readable report of all the evidence collected."""
        lines = [f"# Report DORY - run {self.run_id}", "",
                 f"Evidence collected: {len(self.items)}", ""]
        for ev in self.items:
            mark = "[OK]" if ev.status == "ok" else "[XX]"
            lines.append(f"{mark} [{ev.timestamp}] {ev.tool} -> {ev.target}")
            lines.append(f"    {ev.summary}")
            if ev.error:
                lines.append(f"    error: {ev.error}")
        return "\n".join(lines)
