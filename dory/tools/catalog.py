"""Catalogo degli strumenti. Aggiungerne uno = una riga."""
from __future__ import annotations

from .base import Tool
from .command_tool import CommandTool
from .web_recon import WebReconTool


def default_tools() -> dict[str, Tool]:
    tools: list[Tool] = [
        WebReconTool(),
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
        ),
        CommandTool(
            name="wpscan", binary="wpscan",
            args=["--url", "{target}", "--no-banner"],
            description="Scanner per siti WordPress (richiede wpscan installato).",
        ),
        # Aggiungerne altri = una riga, es.:
        # CommandTool("whatweb", "whatweb", ["{target}"], "Identifica tecnologie web."),
    ]
    return {t.name: t for t in tools}
