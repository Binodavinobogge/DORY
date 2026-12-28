"""Common interface for every DORY tool."""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """A tool's raw result."""

    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class Tool:
    """Base class: every concrete tool inherits from this."""

    name: str = "tool"
    description: str = ""

    def param_help(self) -> dict[str, str]:
        """Allowed params: name -> explanation. Empty = no params.

        Tells the LLM brain WHICH params it may pick.
        Anything not listed here is ignored (safety)."""
        return {}

    def param_choices(self) -> dict[str, list[str]]:
        """For params with FIXED values: name -> allowed values.

        The validator rejects any other value the LLM picks."""
        return {}

    def missing(self) -> str | None:
        """Why the tool can't run on this machine. None = ready to go."""
        binary = getattr(self, "binary", None)
        if binary and not shutil.which(binary):
            return f"'{binary}' is not installed or not on PATH"
        return None

    def interrupt(self) -> None:
        """Stops the tool if it is running. Quick tools have nothing to stop."""

    def describe_command(self, target: str, **params: Any) -> str:
        """One line saying what will actually run (shown live in the HUD)."""
        extra = " ".join(f"{k}={v}" for k, v in params.items())
        return f"python · {self.name} {target} {extra}".rstrip()

    def run(self, target: str, **params: Any) -> ToolResult:
        raise NotImplementedError
