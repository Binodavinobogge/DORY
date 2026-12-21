"""Interfaccia comune a tutti gli strumenti di DORY."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """Il risultato grezzo di uno strumento."""

    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class Tool:
    """Classe base: ogni strumento concreto eredita da qui."""

    name: str = "tool"
    description: str = ""

    def param_help(self) -> dict[str, str]:
        """Parametri ammessi: nome -> spiegazione. Vuoto = nessun parametro.

        Serve al cervello LLM per sapere QUALI parametri puo' scegliere.
        Tutto cio' che non e' elencato qui viene ignorato (sicurezza)."""
        return {}

    def param_choices(self) -> dict[str, list[str]]:
        """Per i parametri con valori FISSI: nome -> valori ammessi.

        Il validatore rifiuta qualsiasi altro valore scelto dall'LLM."""
        return {}

    def run(self, target: str, **params: Any) -> ToolResult:
        raise NotImplementedError
