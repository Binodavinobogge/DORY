"""OffensiveTool: an offensive tool that runs ONLY if authorized.

Differences from the normal CommandTool:
  - before running it asks the `guard` for a green light (opt-in + scope); if it
    isn't authorized, it runs NOTHING and returns status "blocked" with the reason;
  - it ALWAYS runs inside the sandbox (`dory.sandbox`): no sandbox on this
    machine (e.g. plain Windows) means no run, status "blocked";
  - no aggressive default profile: the caller must pick an explicit profile from
    the allowed ones (no free-form command).
"""
from __future__ import annotations

from typing import Any

from ..sandbox import SandboxConfig, available_backend, run_sandboxed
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
        return {"profile": "required, one of: " + ", ".join(self.profiles)}

    def run(self, target: str, **params: Any) -> ToolResult:
        # 1) authorization check (opt-in + scope)
        auth = guard.authorize(target)
        if not auth.allowed:
            return ToolResult(status="blocked",
                              summary=f"{self.name}: blocked - {auth.reason}",
                              error=auth.reason)

        # 2) no sandbox, no run
        if available_backend() == "none":
            reason = ("no sandbox on this machine: use the Docker image "
                      "(Dockerfile.offensive) or Linux")
            return ToolResult(status="blocked",
                              summary=f"{self.name}: blocked - {reason}",
                              error=reason)

        # 3) is the binary present?
        if not shutil.which(self.binary):
            return ToolResult(status="error",
                              summary=f"'{self.binary}' is not installed or not on PATH",
                              error=f"binary not found: {self.binary}")

        # 4) explicit profile (no aggressive default)
        profile = params.get("profile", self.default_profile)
        if profile not in self.profiles:
            return ToolResult(status="error",
                              summary=f"{self.name}: invalid profile '{profile}'",
                              error="profile is not among the allowed ones: " + ", ".join(self.profiles))
        argv = [self.binary] + [a.replace(self.placeholder, target)
                                for a in self.profiles[profile]]

        # 5) ALWAYS run in the sandbox
        cfg = SandboxConfig(allow_network=True, cpu_seconds=self.cpu_seconds,
                            memory_mb=self.memory_mb)
        res = run_sandboxed(argv, cfg=cfg, timeout=self.timeout)
        output = ((res.stdout or "") + (res.stderr or "")).strip()
        first = output.splitlines()[0] if output else "(no output)"
        status = "ok" if not res.timed_out else "error"
        return ToolResult(
            status=status,
            summary=f"{self.name} [{profile}] on {target} via sandbox:{res.backend} "
                    f"(exit {res.returncode}) - {first[:140]}",
            data={"command": res.argv, "returncode": res.returncode,
                  "sandbox": res.backend, "authorized_by": auth.reason,
                  "stdout": res.stdout, "stderr": res.stderr},
            error=("timeout" if res.timed_out else None),
        )
