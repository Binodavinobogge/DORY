"""Catalogo degli strumenti di DORY.

Qui si registrano TUTTI gli strumenti disponibili. Aggiungerne uno = una riga.
Il cervello (regole o LLM) sceglie tra questi, per nome.

Due famiglie:
  1) strumenti scritti in Python (girano sempre, nessuna installazione):
     web_recon, tls_info, http_paths.
  2) strumenti esterni avvolti da CommandTool (girano solo se il binario e'
     installato; altrimenti lo strumento riporta "non installato" senza
     bloccare il ciclo). Nel Dockerfile li installiamo noi.
"""
from __future__ import annotations

from .base import Tool
from .command_tool import CommandTool
from .web_recon import WebReconTool
from .tls_info import TlsInfoTool
from .http_paths import HttpPathsTool


def default_tools() -> dict[str, Tool]:
    tools: list[Tool] = [
        # --- Strumenti Python, sempre disponibili (sola lettura) ---
        WebReconTool(),
        TlsInfoTool(),
        HttpPathsTool(),

        # --- Ricognizione DNS / dominio (comandi di sistema) ---
        CommandTool(
            name="dig", binary="dig",
            args=["+nocmd", "{target}", "ANY", "+noall", "+answer"],
            description="Interrogazione DNS con dig (record del dominio).",
        ),
        CommandTool(
            name="host", binary="host",
            args=["{target}"],
            description="Risoluzione DNS rapida di un host con 'host'.",
        ),
        CommandTool(
            name="whois", binary="whois",
            args=["{target}"],
            description="Dati di registrazione di un dominio/IP (whois).",
        ),
        CommandTool(
            name="dnsrecon", binary="dnsrecon",
            args=["-d", "{target}"],
            description="Enumerazione DNS piu' approfondita (dnsrecon).",
            timeout=180.0,
        ),

        # --- Rete / porte ---
        CommandTool(
            name="nmap", binary="nmap",
            args=["-Pn", "-F", "{target}"],
            profiles={
                "fast": ["-Pn", "-F", "{target}"],              # porte comuni
                "full": ["-Pn", "-p-", "{target}"],             # tutte le porte
                "service": ["-Pn", "-sV", "-F", "{target}"],    # rileva i servizi
            },
            description="Scansione porte con nmap. Profili: fast (porte comuni), "
                        "full (tutte le porte), service (rileva versioni dei servizi).",
            timeout=300.0,
        ),

        # --- Web: tecnologie, WAF, vulnerabilita' note ---
        CommandTool(
            name="whatweb", binary="whatweb",
            args=["--color=never", "{target}"],
            description="Identifica le tecnologie di un sito web (whatweb).",
        ),
        CommandTool(
            name="wafw00f", binary="wafw00f",
            args=["{target}"],
            description="Rileva la presenza di un WAF (firewall applicativo).",
        ),
        CommandTool(
            name="nikto", binary="nikto",
            args=["-host", "{target}", "-ask", "no"],
            description="Scanner di problemi noti su web server (nikto).",
            timeout=600.0,
        ),
        CommandTool(
            name="wpscan", binary="wpscan",
            args=["--url", "{target}", "--no-banner"],
            description="Scanner per siti WordPress (richiede wpscan installato).",
            timeout=300.0,
        ),

        # --- TLS/SSL (configurazione del certificato) ---
        CommandTool(
            name="sslscan", binary="sslscan",
            args=["{target}"],
            description="Analizza cifrari e configurazione TLS/SSL (sslscan).",
        ),
    ]
    return {t.name: t for t in tools}
