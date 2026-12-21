"""OffensiveTool: uno strumento offensivo che parte SOLO se autorizzato.

Differenze rispetto al normale CommandTool:
  - prima di eseguire chiede il via libera al `guard` (opt-in + scope); se non e'
    autorizzato, NON esegue nulla e restituisce stato "blocked" con il motivo;
  - esegue SEMPRE dentro la sandbox (`dory.sandbox`), con limiti di CPU/memoria;
  - niente profilo di default aggressivo: chi lancia deve scegliere un profilo
    esplicito tra quelli ammessi (nessun comando libero).
"""
from __future__ import annotations

from typing import Any

from ..sandbox import SandboxConfig, run_sandboxed
import shutil

from ..tools.base import Tool, ToolResult
from . import guard


class OffensiveTool(Tool):
    category = "offensive"

    def __init__(self, name: str, binary: str, description: str,
                 profiles: dict[str, list[str]], default_profile: str,
                 placeholder: str = "{target}", timeout: float = 300.0,
                 memory_mb: int = 1024, cpu_seconds: int = 300):
        self.name = name
        self.binary = binary
        self.description = description
        self.profiles = profiles
        self.default_profile = default_profile
        self.placeholder = placeholder
        self.timeout = timeout
        self.memory_mb = memory_mb
        self.cpu_seconds = cpu_seconds

    def param_help(self) -> dict[str, str]:
        return {"profile": "obbligatorio, uno tra: " + ", ".join(self.profiles)}

    def run(self, target: str, **params: Any) -> ToolResult:
        # 1) controllo autorizzazione (opt-in + scope)
        auth = guard.authorize(target)
        if not auth.allowed:
            return ToolResult(status="blocked",
                              summary=f"{self.name}: bloccato - {auth.reason}",
                              error=auth.reason)

        # 2) binario presente?
        if not shutil.which(self.binary):
            return ToolResult(status="error",
                              summary=f"'{self.binary}' non installato o non nel PATH",
                              error=f"binary non trovato: {self.binary}")

        # 3) profilo esplicito (nessun default aggressivo)
        profile = params.get("profile", self.default_profile)
        if profile not in self.profiles:
            return ToolResult(status="error",
                              summary=f"{self.name}: profilo '{profile}' non valido",
                              error="profilo non tra quelli ammessi: " + ", ".join(self.profiles))
        argv = [self.binary] + [a.replace(self.placeholder, target)
                                for a in self.profiles[profile]]

        # 4) esecuzione SEMPRE in sandbox
        cfg = SandboxConfig(allow_network=True, cpu_seconds=self.cpu_seconds,
                            memory_mb=self.memory_mb)
        res = run_sandboxed(argv, cfg=cfg, timeout=self.timeout)
        output = ((res.stdout or "") + (res.stderr or "")).strip()
        first = output.splitlines()[0] if output else "(nessun output)"
        status = "ok" if not res.timed_out else "error"
        return ToolResult(
            status=status,
            summary=f"{self.name} [{profile}] su {target} via sandbox:{res.backend} "
                    f"(exit {res.returncode}) - {first[:140]}",
            data={"command": res.argv, "returncode": res.returncode,
                  "sandbox": res.backend, "authorized_by": auth.reason,
                  "stdout": res.stdout, "stderr": res.stderr},
            error=("timeout" if res.timed_out else None),
        )
