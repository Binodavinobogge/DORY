"""Strumento: controlla percorsi web comuni (sola lettura).

Fa una GET HTTP leggera verso una lista di percorsi noti (robots.txt, sitemap,
pannelli di amministrazione, file sensibili tipici lasciati esposti per errore)
e riporta quali rispondono. Utile in ricognizione autorizzata per capire cosa
e' raggiungibile. NON e' un brute-force: la lista e' corta e fissa, nessun
dizionario, nessuna azione che modifichi il bersaglio.
Solo stdlib + certifi.
"""
from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from typing import Any

from .base import Tool, ToolResult

USER_AGENT = "DORY-scanner/0.1 (+authorized-testing-only)"

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()

# Percorsi comuni da verificare. Sola lettura, nessun dizionario di brute-force.
_COMMON_PATHS = [
    "/robots.txt",
    "/sitemap.xml",
    "/.git/config",
    "/.env",
    "/admin/",
    "/login",
    "/wp-login.php",
    "/server-status",
]


class HttpPathsTool(Tool):
    name = "http_paths"
    description = ("Controlla una lista corta di percorsi web comuni "
                   "(robots.txt, sitemap, pannelli admin, file sensibili) e "
                   "riporta quali rispondono. Sola lettura, nessun brute-force.")

    def param_help(self) -> dict[str, str]:
        return {"timeout": "secondi massimi per ogni richiesta (numero, default 6)"}

    def run(self, target: str, timeout: Any = 6.0, **params: Any) -> ToolResult:
        try:
            timeout = float(timeout)
        except (TypeError, ValueError):
            timeout = 6.0

        base = target.rstrip("/")
        if not base.startswith(("http://", "https://")):
            base = "https://" + base

        results: dict[str, int] = {}
        interesting: list[str] = []
        for path in _COMMON_PATHS:
            url = base + path
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=timeout,
                                            context=_SSL_CONTEXT) as resp:
                    code = resp.status
            except urllib.error.HTTPError as e:
                code = e.code
            except Exception:
                code = 0  # irraggiungibile / errore di rete
            results[path] = code
            if code == 200:
                interesting.append(path)

        raggiunti = [p for p, c in results.items() if c and c != 0]
        data = {"base": base, "results": results, "found_200": interesting}
        if raggiunti:
            summary = (f"{base}: {len(interesting)} percorsi con 200 "
                       f"({', '.join(interesting) or 'nessuno'}); "
                       f"{len(raggiunti)} hanno risposto in tutto")
            status = "ok"
        else:
            summary = f"{base}: nessun percorso raggiungibile (host non risponde?)"
            status = "error"
        return ToolResult(status=status, summary=summary, data=data)
