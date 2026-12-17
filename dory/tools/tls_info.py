"""Strumento: informazioni sul certificato TLS/SSL di un host. Sola lettura.

Si collega alla porta TLS (443 di default), legge il certificato del server e
riporta emittente, soggetto, validita' e domini coperti (SAN). Non invia dati,
non modifica nulla: apre solo la connessione e legge il certificato.
Solo libreria standard Python (ssl + socket), piu' certifi per le CA.
"""
from __future__ import annotations

import socket
import ssl
from typing import Any

from .base import Tool, ToolResult

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()


def _clean_host(target: str) -> str:
    """Toglie schema (https://), eventuale path e porta: resta solo l'host."""
    host = target.replace("https://", "").replace("http://", "")
    host = host.split("/")[0]      # via il path
    host = host.split(":")[0]      # via la porta scritta nell'URL
    return host


class TlsInfoTool(Tool):
    name = "tls_info"
    description = ("Legge il certificato TLS di un host (porta 443 di default): "
                   "emittente, soggetto, validita' e domini coperti (SAN). Sola lettura.")

    def param_help(self) -> dict[str, str]:
        return {"port": "porta TLS da contattare (numero, default 443)"}

    def run(self, target: str, port: Any = 443, **params: Any) -> ToolResult:
        host = _clean_host(target)
        try:
            port = int(port)
        except (TypeError, ValueError):
            port = 443

        try:
            with socket.create_connection((host, port), timeout=10) as sock:
                with _SSL_CONTEXT.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert()
                    version = ssock.version()        # es. TLSv1.3
        except Exception as e:
            return ToolResult(
                status="error",
                summary=f"TLS non leggibile su {host}:{port}",
                error=f"{type(e).__name__}: {e}",
            )

        subject = dict(x[0] for x in cert.get("subject", []))
        issuer = dict(x[0] for x in cert.get("issuer", []))
        sans = [v for (k, v) in cert.get("subjectAltName", []) if k == "DNS"]

        data = {
            "host": host, "port": port, "tls_version": version,
            "subject": subject, "issuer": issuer,
            "not_before": cert.get("notBefore"), "not_after": cert.get("notAfter"),
            "san": sans,
        }
        emittente = issuer.get("organizationName") or issuer.get("commonName") or "?"
        summary = (f"TLS {host}:{port} ({version}) - emesso da {emittente}, "
                   f"scade {cert.get('notAfter')}, {len(sans)} domini (SAN)")
        return ToolResult(status="ok", summary=summary, data=data)
