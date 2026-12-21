"""Adattatore universale per strumenti esterni (nmap, whatweb, ...).

SICUREZZA: eseguiamo come LISTA di argomenti (shell=False) → niente injection.
Il cervello LLM NON scrive comandi liberi: puo' solo scegliere un "profilo"
tra quelli che definiamo noi (es. nmap: fast/full/service). Qualsiasi altro
parametro viene ignorato.
"""
from __future__ import annotations

import shutil
import subprocess
from typing import Any

from .base import Tool, ToolResult


class CommandTool(Tool):
    def __init__(self, name: str, binary: str, args: list[str], description: str,
                 profiles: dict[str, list[str]] | None = None,
                 placeholder: str = "{target}", timeout: float = 120.0):
        self.name = name
        self.binary = binary
        self.args = args                      # argomenti di default
        self.description = description
        self.profiles = profiles or {}        # profili ammessi: nome -> argomenti
        self.placeholder = placeholder
        self.timeout = timeout

    def param_help(self) -> dict[str, str]:
        if self.profiles:
            return {"profile": "uno tra: " + ", ".join(self.profiles)}
        return {}

    def param_choices(self) -> dict[str, list[str]]:
        return {"profile": list(self.profiles)} if self.profiles else {}

    def run(self, target: str, **params: Any) -> ToolResult:
        path = shutil.which(self.binary)
        if not path:
            return ToolResult(status="error",
                              summary=f"'{self.binary}' non installato o non nel PATH",
                              error=f"binary non trovato: {self.binary}")

        # scegliamo gli argomenti: un profilo valido, altrimenti quelli di default
        profile = params.get("profile")
        chosen = self.profiles.get(profile, self.args) if self.profiles else self.args
        argv = [path] + [a.replace(self.placeholder, target) for a in chosen]

        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return ToolResult(status="error",
                              summary=f"{self.name}: timeout dopo {self.timeout:.0f}s",
                              error="timeout")
        except Exception as e:
            return ToolResult(status="error", summary=f"{self.name}: errore di esecuzione",
                              error=f"{type(e).__name__}: {e}")

        output = ((proc.stdout or "") + (proc.stderr or "")).strip()
        prima = output.splitlines()[0] if output else "(nessun output)"
        used = profile if profile in self.profiles else "default"
        return ToolResult(
            status="ok",
            summary=f"{self.name} [{used}] su {target} (exit {proc.returncode}) - {prima[:160]}",
            data={"command": argv, "returncode": proc.returncode,
                  "stdout": proc.stdout, "stderr": proc.stderr},
        )
