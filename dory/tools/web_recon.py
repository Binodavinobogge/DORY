"""Tool: read-only web (HTTP) recon. Stdlib + certifi only."""
from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.request
from typing import Any

from .base import Tool, ToolResult
from .target import parse_target

USER_AGENT = "DORY-scanner/0.1 (+authorized-testing-only)"

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()

_TECH_HINTS = {
    "x-powered-by": "X-Powered-By", "x-aspnet-version": "ASP.NET",
    "x-drupal-cache": "Drupal", "x-generator": "X-Generator",
}
_COOKIE_HINTS = {
    "wordpress": "WordPress", "wp-": "WordPress", "phpsessid": "PHP",
    "jsessionid": "Java", "laravel_session": "Laravel", "csrftoken": "Django",
}


def _extract_title(html: str) -> str | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else None


def _detect_tech(headers: dict[str, str], html: str = "") -> list[str]:
    found: list[str] = []
    # the page itself often says it: <meta name="generator" content="WordPress 6.8">
    for tag in re.findall(r"<meta\b[^>]*>", html, re.IGNORECASE):
        if re.search(r"name=[\"']?generator\b", tag, re.IGNORECASE):
            m = re.search(r"content=[\"']([^\"']+)", tag, re.IGNORECASE)
            if m:
                found.append(f"Generator: {m.group(1).strip()[:80]}")
    if re.search(r"""(?:src|href)=["'][^"']*/wp-(?:content|includes)/""", html, re.IGNORECASE):
        found.append("WordPress")
    if headers.get("server"):
        found.append(f"Server: {headers['server']}")
    for h, label in _TECH_HINTS.items():
        if h in headers:
            found.append(f"{label}: {headers[h]}" if headers[h] else label)
    cookie = headers.get("set-cookie", "").lower()
    for needle, label in _COOKIE_HINTS.items():
        if needle in cookie and label not in found:
            found.append(label)
    return found


class WebReconTool(Tool):
    name = "web_recon"
    description = ("Read-only web recon: an HTTP GET to a URL that returns "
                   "status, headers, title and the technologies it can infer.")

    def param_help(self) -> dict[str, str]:
        return {"timeout": "max seconds to wait (number, default 10)"}

    def describe_command(self, target: str, **params: Any) -> str:
        url = target if target.startswith(("http://", "https://")) else "https://" + target
        return f"python · GET {url}"

    def run(self, target: str, timeout: Any = 10.0, **params: Any) -> ToolResult:
        try:
            timeout = float(timeout)
        except (TypeError, ValueError):
            timeout = 10.0
        if target.lower().startswith(("http://", "https://")):
            return self._get(target, timeout)
        # no scheme: https first, then plain http (many devices only have that)
        try:
            t = parse_target(target)
        except ValueError as e:
            return ToolResult(status="error", summary=f"Could not reach {target}", error=str(e))
        first = self._get(t.url("https"), timeout)
        if first.status == "ok":
            return first
        second = self._get(t.url("http"), timeout)
        if second.status == "ok":
            second.data["https_error"] = first.error
            return second
        return first

    def _get(self, target: str, timeout: float) -> ToolResult:
        req = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CONTEXT) as resp:
                raw = resp.read(200_000)
                headers = {k.lower(): v for k, v in resp.headers.items()}
                charset = resp.headers.get_content_charset() or "utf-8"
                html = raw.decode(charset, errors="replace")
                data = {
                    "asked_url": target, "final_url": resp.geturl(), "status_code": resp.status,
                    "headers": headers, "title": _extract_title(html),
                    "technologies": _detect_tech(headers, html),
                    "scripts": len(re.findall(r"<script\b[^>]*\bsrc=", html, re.IGNORECASE)),
                }
                techs = ", ".join(data["technologies"]) or "none detected"
                summary = (f"HTTP {resp.status} on {resp.geturl()} - "
                           f"title: {data['title'] or 'n/a'} - technologies: {techs}")
                return ToolResult(status="ok", summary=summary, data=data)
        except urllib.error.HTTPError as e:
            headers = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
            data = {"asked_url": target, "final_url": target, "status_code": e.code, "headers": headers,
                    "title": None, "technologies": _detect_tech(headers)}
            return ToolResult(status="ok",
                              summary=f"HTTP {e.code} on {target} (error response)",
                              data=data)
        except Exception as e:
            return ToolResult(status="error", summary=f"Could not reach {target}",
                              error=f"{type(e).__name__}: {e}")
