"""What the evidence says, as plain facts the rules can ask about.

The rules in `dory_brain.py` should read like sentences ("if port 445 is
open..."). All the digging through raw tool output happens here, once.
It only reports what the tools really returned: no guessing.
"""
from __future__ import annotations

import os
import re
from typing import Any, Iterable

from ..tools.target import Target, parse_target

# open ports, in the words of nmap / masscan / rustscan / naabu
_NMAP = re.compile(r"^(\d+)/(tcp|udp)\s+open\s+(\S+)", re.M)
_MASSCAN = re.compile(r"open port (\d+)/(tcp|udp)")
_HOST_PORT = re.compile(r"^(?:Open )?(?:[\w.\-]+|\[[0-9a-fA-F:]+\]):(\d+)\s*$", re.M)
_COLORS = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_SCANNERS = ("nmap", "masscan", "rustscan", "naabu")

# tools whose output NAMES the site's technologies
_FINGERPRINT = ("whatweb", "httpx", "webanalyze", "cmseek")
# tools whose output is made of links found on, or archived about, the site
_LINKS = ("katana", "gospider", "gau", "waymore")

_CDN = ("cloudflare", "akamai", "fastly", "cloudfront", "sucuri", "incapsula")
_CLOUD = ("amazonaws", "amazons3", "x-amz-", "azure", "windows.net", "x-ms-",
          "googleapis", "x-goog-", "googleusercontent", "cloudfront")
_DYNAMIC = ("php", "asp.net", "java", "laravel", "django", "express", "jsp")
_WEAK_TLS = re.compile(r"^\s*(SSLv2|SSLv3|TLSv1\.0|TLSv1\.1)\s+enabled", re.M | re.I)
_ENGINE_KEYS = ("SHODAN_API_KEY", "CENSYS_API_TOKEN", "CENSYS_API_ID", "FOFA_KEY",
                "QUAKE_TOKEN", "HUNTER_API_KEY", "ZOOMEYE_API_KEY", "NETLAS_API_KEY",
                "CRIMINALIP_API_KEY")


class Facts:
    def __init__(self, evidence: Iterable[Any]):
        self.evidence = list(evidence)
        self.ran = {ev.tool for ev in self.evidence}
        self.worked = {ev.tool for ev in self.evidence if ev.status == "ok"}
        self.target = self._target()
        self.ports = self._ports()

        recon = self._data("web_recon") if "web_recon" in self.worked else {}
        self.headers = {str(k).lower(): str(v)
                        for k, v in (recon.get("headers") or {}).items()}
        self._head_text = " ".join(f"{k}: {v}" for k, v in self.headers.items()).lower()
        # a port typed in the target (host:8080) is the only one that counts
        typed = self.target.port
        self.web = "web_recon" in self.worked or (
            self.open(typed) if typed else self.open(80, 443))
        final = self._answered_url(recon)
        self.https = (final.startswith("https://") or "tls_info" in self.worked
                      or (not typed and self.open(443)))
        # the scheme that really answered, for tools that need a full URL
        self.scheme = ("https" if final.startswith("https://")
                       or (not final and self.https) else "http")

        self.tech = " ".join([*map(str, recon.get("technologies") or []),
                              *(self.out(t) for t in _FINGERPRINT)]).lower()
        self.links = " ".join(self.out(t) for t in _LINKS)
        self.scripts = bool(recon.get("scripts")) or ".js" in self.links
        self.dynamic = (any(d in self.tech for d in _DYNAMIC)
                        or bool(re.search(r"https?://\S+\?\S*=", self.links)))
        self.cms = self._cms()

        self.cdn = (any(c in self._head_text for c in _CDN)
                    or any(k in self.out("cdncheck") for k in ("[cdn]", "[waf]")))
        self.cloud = any(c in self._head_text + self.out("cdncheck").lower()
                         for c in _CLOUD + ("[cloud]",))
        self.waf = bool(re.search(r"\b(is|be) behind\b", self.out("wafw00f")))
        self.cors = "access-control-allow-origin" in self.headers
        self.api = ("json" in self.headers.get("content-type", "")
                    or "/api" in self.links)

        self.mail = bool(re.search(r"\sMX\s", self.out("dig"))
                         or "mail is handled by" in self.out("host"))
        self.weak_tls = bool(_WEAK_TLS.search(self.out("sslscan")))
        self.snmp = self.open(161) or bool(re.search(r"\[[^\]]+\]\s+\S", "\n".join(
            line for line in self.out("onesixtyone").splitlines()
            if not line.startswith("Scanning"))))
        # a .git folder left reachable on the web server (recon's http_paths)
        _paths = self._data("http_paths")
        self.git_exposed = any(str(p).startswith("/.git")
                               for p in (_paths.get("found_200") or []))

    # ------------------------------------------------------------ helpers
    def _data(self, tool: str) -> dict:
        for ev in reversed(self.evidence):
            if ev.tool == tool:
                return ev.data or {}
        return {}

    def out(self, tool: str) -> str:
        """What a tool printed (also when it ran out of time half way)."""
        return _COLORS.sub("", str(self._data(tool).get("stdout") or ""))

    def open(self, *ports: int) -> bool:
        return any(p in self.ports for p in ports)

    def _target(self) -> Target:
        # the agent works on one target: every piece of evidence names it
        try:
            return parse_target(self.evidence[0].target)
        except (IndexError, ValueError):
            return Target(raw="", host="")

    def _answered_url(self, recon: dict) -> str:
        """Where the target itself answered. A redirect to somebody else's
        site says nothing about this one, so the first address counts then."""
        final = str(recon.get("final_url") or "")
        asked = str(recon.get("asked_url") or final)
        try:
            same = parse_target(final).domain == self.target.domain
        except ValueError:
            same = False
        return final if same else asked

    def _ports(self) -> set[int]:
        text = "\n".join(self.out(t) for t in _SCANNERS)
        found = [m[0] for r in (_NMAP, _MASSCAN) for m in r.findall(text)]
        return {int(p) for p in found + _HOST_PORT.findall(text)}

    def _cms(self) -> str:
        for name in ("wordpress", "joomla", "drupal"):
            if name in self.tech:
                return name
        paths = self._data("http_paths")
        codes = list((paths.get("results") or {}).values())
        # a site that says 200 to everything proves nothing
        if "/wp-login.php" in (paths.get("found_200") or []) and set(codes) != {200}:
            return "wordpress"
        return ""

    @property
    def asn_key(self) -> bool:
        """asnmap only works with a (free) ProjectDiscovery key."""
        return (bool(os.environ.get("PDCP_API_KEY")) or os.path.exists(
            os.path.expanduser("~/.pdcp/credentials.yaml")))

    @property
    def search_keys(self) -> bool:
        """Is there a key for Shodan, Censys & co.? Without one uncover can't work."""
        return (any(os.environ.get(k) for k in _ENGINE_KEYS)
                or os.path.exists(os.path.expanduser(
                    "~/.config/uncover/provider-config.yaml")))
