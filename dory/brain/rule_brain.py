"""Cervello a REGOLE (gratis, nessun LLM, nessuna chiave).

Non e' "intelligenza": sono semplici regole if/else scritte da noi, che
LEGGONO le prove raccolte e decidono il prossimo passo. Serve a mostrare la
differenza con uno script fisso: qui la scelta DIPENDE da cosa si e' trovato.

Ha la stessa 'forma' degli altri cervelli (metodo decide -> Decision), quindi
l'agente non cambia di una riga. Un domani lo sostituisci con l'LLM e basta.
"""
from __future__ import annotations

from .base import Brain, Decision


class RuleBrain(Brain):
    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        gia_fatti = {ev.tool for ev in evidence}

        # REGOLA 1: si parte sempre dalla ricognizione web (se c'e' e non fatta)
        if "web_recon" in tools and "web_recon" not in gia_fatti:
            return Decision("use_tool", "web_recon",
                            reason="Prima capisco cos'e': ricognizione web.")

        # REGOLA 2: SE la ricognizione ha trovato WordPress E ho wpscan -> usalo
        testo_prove = " ".join((ev.summary or "").lower() for ev in evidence)
        if "wordpress" in testo_prove and "wpscan" in tools and "wpscan" not in gia_fatti:
            return Decision("use_tool", "wpscan",
                            reason="Ho visto WordPress: approfondisco con wpscan.")

        # REGOLA 3: scansione porte con nmap (se c'e' e non fatta)
        if "nmap" in tools and "nmap" not in gia_fatti:
            return Decision("use_tool", "nmap",
                            reason="Controllo le porte aperte con nmap.")

        # REGOLA 4: non c'e' altro di utile da fare -> stop
        return Decision("stop", reason="Ricognizione di base completata.")
