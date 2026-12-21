"""Turns evidence into ATTACK SURFACE rows: ports, web paths, TLS, HTTP.

Reads what the tools really returned (no guessing): nmap's output, the
http_paths codes, the tls_info certificate, the web_recon response.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

_NMAP_PORT = re.compile(r"^(\d+)/(tcp|udp)\s+open\S*\s+(\S+)(?:\s+(.*))?$")
_NOTES = {200: "", 401: "auth required", 403: "forbidden",
          301: "redirect", 302: "redirect", 500: "server error"}
_WORTH = ("/server-status", "/.git/config", "/.env", "/admin/", "/wp-login.php")


@dataclass
class Row:
    kind: str           # PORT / PATH / TLS / HTTP / DNS ...
    key: str            # e.g. "22", "200", "TLSv1.3"
    value: str          # e.g. "ssh", "/robots.txt"
    note: str = ""      # dim extra info
    hot: bool = False   # worth a look (highlighted)

    def ident(self) -> tuple:
        return (self.kind, self.key, self.value)


def _get(ev: Any, name: str, default: Any = None) -> Any:
    if isinstance(ev, dict):
        return ev.get(name, default)
    return getattr(ev, name, default)


def rows_from_evidence(ev: Any) -> list[Row]:
    tool = _get(ev, "tool", "")
    data = _get(ev, "data") or {}
    if _get(ev, "status") != "ok" or not isinstance(data, dict):
        return []
    rows: list[Row] = []

    if tool == "web_recon" and data.get("status_code"):
        server = (data.get("headers") or {}).get("server", "")
        title = data.get("title")
        rows.append(Row("HTTP", str(data["status_code"]),
                        f'"{title}"' if title else data.get("final_url", ""), server))

    elif tool == "http_paths":
        for path, code in (data.get("results") or {}).items():
            if not code or code == 404:
                continue
            note = _NOTES.get(code, "")
            hot = code == 200 and path in _WORTH
            if hot:
                note = "◂ worth a look"
            rows.append(Row("PATH", str(code), path, note, hot))

    elif tool == "tls_info" and data.get("tls_version"):
        issuer = data.get("issuer") or {}
        name = issuer.get("organizationName") or issuer.get("commonName") or "?"
        sans = data.get("san") or []
        rows.append(Row("TLS", data["tls_version"], f"issuer {name}",
                        f"SAN ×{len(sans)}" if sans else ""))

    elif "stdout" in data:
        for line in (data.get("stdout") or "").splitlines():
            m = _NMAP_PORT.match(line.strip())
            if m:
                port, proto, service, version = m.groups()
                key = port if proto == "tcp" else f"{port}/{proto}"
                rows.append(Row("PORT", key, service, (version or "").strip()))
    return rows


def build_surface(evidence: Iterable[Any]) -> list[Row]:
    """All rows from all the evidence, without duplicates, in a stable order."""
    seen: dict[tuple, Row] = {}
    for ev in evidence:
        for r in rows_from_evidence(ev):
            seen[r.ident()] = r
    order = {"PATH": 0, "PORT": 1, "TLS": 2, "HTTP": 3}

    def sort_key(r: Row):
        num = int(re.sub(r"\D", "", r.key) or 0) if r.kind == "PORT" else 0
        return (order.get(r.kind, 9), num)
    return sorted(seen.values(), key=sort_key)
