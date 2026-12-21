"""Il "guardiano" dei moduli offensivi.

I moduli offensivi (brute-force, injection) possono fare danni e sono legittimi
SOLO su sistemi di cui hai l'autorizzazione scritta. Per questo non partono mai
da soli: devono superare DUE controlli, entrambi nel CODICE (non nel prompt).

1. OPT-IN esplicito: la variabile d'ambiente DORY_OFFENSIVE deve valere "1".
   Senza, i moduli offensivi non vengono nemmeno caricati nel catalogo.

2. SCOPE (ambito autorizzato): il bersaglio deve comparire in un file di scope
   (DORY_SCOPE_FILE, default `dory-scope.txt`): una riga per host o dominio
   autorizzato. Se il bersaglio non e' in lista, lo strumento si RIFIUTA di
   partire. Questo imita la regola d'oro del pentest: non tocchi nulla fuori
   dall'ambito concordato.

Questo file NON serve a eludere controlli: serve a imporne uno.
"""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from urllib.parse import urlparse


def offensive_enabled() -> bool:
    """True solo se l'utente ha fatto opt-in esplicito."""
    return os.environ.get("DORY_OFFENSIVE", "").strip() in {"1", "true", "yes", "on"}


def scope_file_path() -> str:
    return os.environ.get("DORY_SCOPE_FILE", "dory-scope.txt")


def _host_of(target: str) -> str:
    """Estrae l'host puro da un bersaglio (url, host:porta, host)."""
    t = (target or "").strip()
    if "://" in t:
        t = urlparse(t).hostname or ""
    else:
        t = t.split("/")[0]
        # togli la porta ma non rompere gli IPv6 tra parentesi
        if t.count(":") == 1 and "]" not in t:
            t = t.split(":")[0]
    return t.strip("[]").lower()


def load_scope(path: str | None = None) -> list[str]:
    """Legge le voci di scope (ignora righe vuote e commenti con #)."""
    path = path or scope_file_path()
    if not os.path.exists(path):
        return []
    entries: list[str] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip().lower()
            if line:
                entries.append(line)
    return entries


def _match(host: str, entry: str) -> bool:
    """host rientra nella voce di scope?

    - uguaglianza esatta (host o IP);
    - sottodominio: host termina con '.' + dominio (es. api.esempio.it in esempio.it);
    - rete CIDR: l'IP dell'host dentro il range (es. 10.0.0.0/24).
    """
    if host == entry:
        return True
    if host.endswith("." + entry):
        return True
    if "/" in entry:  # possibile CIDR
        try:
            net = ipaddress.ip_network(entry, strict=False)
            return ipaddress.ip_address(host) in net
        except ValueError:
            return False
    return False


@dataclass
class Authorization:
    allowed: bool
    reason: str


def authorize(target: str, scope_path: str | None = None) -> Authorization:
    """Decide se un bersaglio e' autorizzato per i moduli offensivi."""
    if not offensive_enabled():
        return Authorization(False,
            "moduli offensivi disattivati (imposta DORY_OFFENSIVE=1 per abilitarli, "
            "solo su sistemi autorizzati)")
    host = _host_of(target)
    if not host:
        return Authorization(False, f"bersaglio non valido: '{target}'")
    scope = load_scope(scope_path)
    if not scope:
        return Authorization(False,
            f"nessuno scope autorizzato: crea '{scope_file_path()}' con gli host "
            "di cui hai l'autorizzazione (una riga per host/dominio/CIDR)")
    for entry in scope:
        if _match(host, entry):
            return Authorization(True, f"'{host}' autorizzato dallo scope ('{entry}')")
    return Authorization(False,
        f"'{host}' NON e' nello scope autorizzato ({scope_file_path()}): rifiuto")
