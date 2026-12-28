"""One target, the form each tool wants.

The user types a host, an IP or a URL. Tools are picky: nmap wants a host,
gobuster a URL, masscan only a numeric IP. This turns whatever was typed into
the right form, so every tool works with every kind of target.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

SCHEMES = ("http", "https")
_LOCAL_SUFFIXES = (".local", ".lan", ".internal", ".localhost", ".test",
                   ".home", ".corp", ".intranet", ".home.arpa")


@dataclass(frozen=True)
class Target:
    raw: str
    host: str                    # no scheme, port or path
    port: int | None = None      # only when written in the target
    scheme: str | None = None    # only when written in the target
    path: str = ""

    @property
    def address(self):
        try:
            return ipaddress.ip_address(self.host)
        except ValueError:
            return None

    @property
    def is_ip(self) -> bool:
        return self.address is not None

    @property
    def is_domain(self) -> bool:
        """A public-looking domain name: worth asking DNS and archives about."""
        return (not self.is_ip and "." in self.host
                and not self.host.endswith(_LOCAL_SUFFIXES))

    @property
    def is_private(self) -> bool:
        """This machine or a local network (home, office, lab)."""
        ip = self.address
        return not ip.is_global if ip is not None else not self.is_domain

    @property
    def is_public(self) -> bool:
        return bool(self.host) and not self.is_private

    @property
    def domain(self) -> str:
        return self.host[4:] if self.host.startswith("www.") else self.host

    def url(self, scheme: str | None = None) -> str:
        """URL without a trailing slash. A scheme typed by the user always wins."""
        host = f"[{self.host}]" if ":" in self.host else self.host
        port = f":{self.port}" if self.port else ""
        chosen = self.scheme or (scheme if scheme in SCHEMES else "https")
        return f"{chosen}://{host}{port}{self.path}"

    def hostport(self, default: int = 443) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        # http://host:8080 says nothing about where TLS lives
        port = self.port if self.port and self.scheme != "http" else default
        return f"{host}:{port}"

    def resolve(self) -> str:
        """Numeric IP, IPv4 first. Raises OSError if the name does not resolve."""
        if self.is_ip:
            return self.host
        found = socket.getaddrinfo(self.host, None, type=socket.SOCK_STREAM)
        found.sort(key=lambda a: a[0] != socket.AF_INET)
        return found[0][4][0]


def parse_target(raw: str) -> Target:
    """Raises ValueError when there is no usable host in the text."""
    text = raw.strip()
    try:
        ipaddress.ip_address(text)
        return Target(raw=raw, host=text)
    except ValueError:
        pass
    m = re.match(r"^(https?)://", text, re.IGNORECASE)
    parts = urlsplit(text if m else "//" + text)
    host = (parts.hostname or "").rstrip(".")
    # a leading dash would be read as an option by the external command
    if not host or host.startswith("-"):
        raise ValueError(f"invalid target: {raw!r}")
    return Target(raw=raw, host=host, port=parts.port,
                  scheme=m.group(1).lower() if m else None,
                  path=parts.path.rstrip("/"))
