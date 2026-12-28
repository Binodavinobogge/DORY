"""Tool: checks common web paths (read-only).

Sends a light HTTP GET to a list of well-known paths (robots.txt, sitemap,
admin panels, typical sensitive files left exposed by mistake) and reports
which ones answer. Useful in authorized recon to see what is reachable. It is
NOT a brute-force: the list is short and fixed, no wordlist, nothing that
changes the target.
Stdlib + certifi only.
"""
from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from typing import Any

from .base import Tool, ToolResult
from .target import SCHEMES, parse_target

USER_AGENT = "DORY-scanner/0.1 (+authorized-testing-only)"

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()

# Common paths to check. Read-only, no brute-force wordlist.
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
    description = ("Checks a short list of common web paths "
                   "(robots.txt, sitemap, admin panels, sensitive files) and "
                   "reports which ones answer. Read-only, no brute-force.")

    def param_help(self) -> dict[str, str]:
        return {"timeout": "max seconds per request (number, default 6)",
                "scheme": "http or https, when the target has none (default https)"}

    def param_choices(self) -> dict[str, list[str]]:
        return {"scheme": list(SCHEMES)}

    def describe_command(self, target: str, **params: Any) -> str:
        base = parse_target(target).url(params.get("scheme"))
        return f"python · GET {base}/{{{len(_COMMON_PATHS)} common paths}}"

    def run(self, target: str, timeout: Any = 6.0, **params: Any) -> ToolResult:
        try:
            timeout = float(timeout)
        except (TypeError, ValueError):
            timeout = 6.0

        base = parse_target(target).url(params.get("scheme"))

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
                code = 0  # unreachable / network error
            results[path] = code
            if code == 200:
                interesting.append(path)

        reached = [p for p, c in results.items() if c and c != 0]
        data = {"base": base, "results": results, "found_200": interesting}
        if reached:
            summary = (f"{base}: {len(interesting)} paths returned 200 "
                       f"({', '.join(interesting) or 'none'}); "
                       f"{len(reached)} answered in total")
            status = "ok"
        else:
            summary = f"{base}: no reachable paths (is the host down?)"
            status = "error"
        return ToolResult(status=status, summary=summary, data=data)
