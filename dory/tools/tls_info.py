"""Tool: a host's TLS/SSL certificate info. Read-only.

Connects to the TLS port (443 by default), reads the server certificate and
reports issuer, subject, validity and covered domains (SAN). It sends no data
and changes nothing: it just opens the connection and reads the certificate.
Python standard library only (ssl + socket), plus certifi for the CAs.
"""
from __future__ import annotations

import socket
import ssl
from typing import Any

from .base import Tool, ToolResult
from .target import parse_target

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()


def _clean_host(target: str) -> str:
    """Strips the scheme (https://), any path and port: only the host is left."""
    return parse_target(target).host


def _default_port(target: str) -> int:
    """The port written in the target (https://host:8443), otherwise 443."""
    return int(parse_target(target).hostport().rsplit(":", 1)[1])


class TlsInfoTool(Tool):
    name = "tls_info"
    description = ("Reads a host's TLS certificate (port 443 by default): "
                   "issuer, subject, validity and covered domains (SAN). Read-only.")

    def param_help(self) -> dict[str, str]:
        return {"port": "TLS port to connect to (number, default: the target's, or 443)"}

    def describe_command(self, target: str, **params: Any) -> str:
        return f"python · TLS handshake {_clean_host(target)}:{params.get('port') or _default_port(target)}"

    def run(self, target: str, port: Any = None, **params: Any) -> ToolResult:
        host = _clean_host(target)
        if port is None:
            port = _default_port(target)
        try:
            port = int(port)
        except (TypeError, ValueError):
            port = 443

        try:
            with socket.create_connection((host, port), timeout=10) as sock:
                with _SSL_CONTEXT.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert()
                    version = ssock.version()        # e.g. TLSv1.3
        except Exception as e:
            return ToolResult(
                status="error",
                summary=f"could not read TLS on {host}:{port}",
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
        issuer_name = issuer.get("organizationName") or issuer.get("commonName") or "?"
        summary = (f"TLS {host}:{port} ({version}) - issued by {issuer_name}, "
                   f"expires {cert.get('notAfter')}, {len(sans)} domains (SAN)")
        return ToolResult(status="ok", summary=summary, data=data)
