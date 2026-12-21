"""Catalogo degli strumenti OFFENSIVI (opt-in, in sandbox).

Questi strumenti NON stanno nel catalogo normale e NON vengono caricati a meno
che l'utente non faccia opt-in esplicito (DORY_OFFENSIVE=1) e definisca uno
scope autorizzato (vedi `guard.py`). Ogni strumento gira dentro la sandbox.

Profili volutamente CONSERVATIVI: servono a verificare, su sistemi autorizzati,
se una debolezza esiste — non a fare piu' rumore/danno del necessario. Chi vuole
di piu' puo' aggiungere profili, restando dentro il suo scope.
"""
from __future__ import annotations

from ..tools.base import Tool
from . import guard
from .base import OffensiveTool


def offensive_tools(force: bool = False) -> dict[str, Tool]:
    """Restituisce i moduli offensivi SOLO se l'opt-in e' attivo.

    Con force=False (default) e opt-in spento, ritorna un dizionario vuoto:
    cosi' un agente autonomo non li vede nemmeno. force=True serve ai test.
    """
    if not force and not guard.offensive_enabled():
        return {}

    tools: list[Tool] = [
        # --- injection SQL (test, non dump di massa) ---
        OffensiveTool(
            "sqlmap", "sqlmap",
            "Test di SQL injection su un URL (sqlmap). Solo su bersagli nello scope.",
            profiles={
                # rilevamento prudente: una tecnica, livello/rischio minimi, non invasivo
                "detect": ["-u", "{target}", "--batch", "--level=1", "--risk=1",
                           "--technique=B", "--crawl=0", "--flush-session"],
                # un filo piu' a fondo, sempre basso rischio
                "basic": ["-u", "{target}", "--batch", "--level=2", "--risk=1",
                          "--technique=BT", "--crawl=0"],
            },
            default_profile="detect", timeout=600.0),

        # --- brute-force credenziali (richiede liste fornite dall'utente) ---
        OffensiveTool(
            "hydra", "hydra",
            "Prova credenziali su un servizio (hydra). Richiede liste in /data "
            "(users.txt, passwords.txt) montate nella sandbox. Solo scope autorizzato.",
            profiles={
                # ssh con liste fornite dall'utente, pochi tentativi paralleli
                "ssh": ["-L", "/data/users.txt", "-P", "/data/passwords.txt",
                        "-t", "4", "-f", "ssh://{target}"],
                "ftp": ["-L", "/data/users.txt", "-P", "/data/passwords.txt",
                        "-t", "4", "-f", "ftp://{target}"],
            },
            default_profile="ssh", timeout=600.0),

        # --- test injection di comando (test mirato) ---
        OffensiveTool(
            "commix", "commix",
            "Test di command injection su un URL (commix). Solo scope autorizzato.",
            profiles={
                "detect": ["--url={target}", "--batch", "--level=1"],
            },
            default_profile="detect", timeout=600.0),

        # --- scanner vulnerabilita' attivo a template (fuzzing DAST) ---
        OffensiveTool(
            "nuclei-dast", "nuclei",
            "Scansione attiva con template fuzzing (nuclei -dast). Piu' invasiva "
            "della ricognizione: solo scope autorizzato.",
            profiles={
                "dast": ["-u", "{target}", "-dast", "-silent", "-rate-limit", "50"],
            },
            default_profile="dast", timeout=600.0),
    ]
    return {t.name: t for t in tools}
