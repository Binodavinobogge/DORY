"""Cervello FINTO (offline): nessun LLM, nessuna chiave API.

Segue la stessa 'forma' di un cervello vero, ma con una regola semplice
scritta da noi: prova ogni strumento disponibile una volta, poi si ferma.
Serve a far girare e capire il CICLO dell'agente senza dipendere da nulla.
Piu' avanti lo sostituiremo con un cervello LLM: cambia solo questa classe.
"""
from __future__ import annotations

from .base import Brain, Decision


class FakeBrain(Brain):
    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        # quali strumenti ho gia' usato? (li leggo dalle prove raccolte)
        gia_usati = {ev.tool for ev in evidence}

        # il primo strumento disponibile che non ho ancora usato -> usalo
        for nome_tool in tools:
            if nome_tool not in gia_usati:
                return Decision(
                    action="use_tool",
                    tool=nome_tool,
                    reason=f"Non ho ancora provato '{nome_tool}', lo uso per l'obiettivo.",
                )

        # ho usato tutto -> ho finito
        return Decision(
            action="stop",
            reason="Ho usato tutti gli strumenti disponibili.",
        )
