"""La "forma" comune a ogni cervello (finto, a regole, o LLM vero).

Un cervello riceve: obiettivo, menu' strumenti, prove raccolte. Risponde con
UNA decisione: quale strumento usare (con quali parametri), oppure fermarsi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Decision:
    """La decisione del cervello per il prossimo passo."""

    action: str                 # "use_tool" oppure "stop"
    tool: str | None = None     # quale strumento (se use_tool)
    params: dict[str, Any] = field(default_factory=dict)  # parametri per lo strumento
    reason: str = ""            # motivo breve
    thought: str = ""           # ragionamento esteso del cervello (ReAct)
    conclusion: str = ""        # conclusione finale, quando action == "stop"


class Brain:
    """Classe base: ogni cervello concreto eredita da qui."""

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        raise NotImplementedError
