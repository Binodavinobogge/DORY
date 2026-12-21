"""Universal adapter for external tools (nmap, whatweb, ...).

SAFETY: we run commands as a LIST of arguments (shell=False) -> no injection.
The LLM brain does NOT write free-form commands: it can only pick a "profile"
from the ones we define (e.g. nmap: fast/full/service). Any other param is
ignored.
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
        self.args = args                      # default arguments
        self.description = description
        self.profiles = profiles or {}        # allowed profiles: name -> arguments
        self.placeholder = placeholder
        self.timeout = timeout

    def param_help(self) -> dict[str, str]:
        if self.profiles:
            return {"profile": "one of: " + ", ".join(self.profiles)}
        return {}

    def param_choices(self) -> dict[str, list[str]]:
        return {"profile": list(self.profiles)} if self.profiles else {}

    def _chosen_args(self, params: dict[str, Any]) -> list[str]:
        profile = params.get("profile")
        return self.profiles.get(profile, self.args) if self.profiles else self.args

    def describe_command(self, target: str, **params: Any) -> str:
        args = [a.replace(self.placeholder, target) for a in self._chosen_args(params)]
        return " ".join([self.binary] + args)

    def run(self, target: str, **params: Any) -> ToolResult:
        path = shutil.which(self.binary)
        if not path:
            return ToolResult(status="error",
                              summary=f"'{self.binary}' is not installed or not on PATH",
                              error=f"binary not found: {self.binary}")

        # pick the arguments: a valid profile, otherwise the defaults
        profile = params.get("profile")
        chosen = self._chosen_args(params)
        argv = [path] + [a.replace(self.placeholder, target) for a in chosen]

        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return ToolResult(status="error",
                              summary=f"{self.name}: timed out after {self.timeout:.0f}s",
                              error="timeout")
        except Exception as e:
            return ToolResult(status="error", summary=f"{self.name}: execution error",
                              error=f"{type(e).__name__}: {e}")

        output = ((proc.stdout or "") + (proc.stderr or "")).strip()
        first = output.splitlines()[0] if output else "(no output)"
        used = profile if profile in self.profiles else "default"
        return ToolResult(
            status="ok",
            summary=f"{self.name} [{used}] on {target} (exit {proc.returncode}) - {first[:160]}",
            data={"command": argv, "returncode": proc.returncode,
                  "stdout": proc.stdout, "stderr": proc.stderr},
        )
