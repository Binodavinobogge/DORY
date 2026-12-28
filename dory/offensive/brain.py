"""Brain for the OFFENSIVE phase.

After the recon scan, this brain reads what recon found and picks the offensive
modules that fit (same if/then shape as the rule brain, just over the recon
facts). It never decides on its own to attack: the agent that uses it is
started ONLY from a person's manual confirmation, and every offensive tool still
goes through the guard (opt-in + confirmed target) and the sandbox before it
runs. If nothing fits, it stops right away.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..brain.base import Brain, Decision
from ..brain.facts import Facts


@dataclass(frozen=True)
class OffRule:
    tool: str                               # offensive tool name (catalog)
    when: Callable[[Facts], bool]           # the "if", read from recon facts
    reason: str                             # why, in words
    params: dict = field(default_factory=dict)


# Order matters: the first fitting, not-yet-run tool is chosen each step.
OFFENSIVE_RULES: list[OffRule] = [
    OffRule("nuclei-dast", lambda f: f.web,
            "The site answers: active scan with fuzzing templates (nuclei -dast).",
            {"profile": "dast"}),
    OffRule("sqlmap", lambda f: f.web and (f.dynamic or f.api),
            "Dynamic pages or an API: testing for SQL injection (sqlmap, cautious).",
            {"profile": "detect"}),
    OffRule("commix", lambda f: f.web and f.dynamic,
            "Dynamic pages: testing for command injection (commix).",
            {"profile": "detect"}),
    OffRule("hydra", lambda f: f.open(22),
            "SSH is open: a cautious credential check (hydra; needs your wordlists).",
            {"profile": "ssh"}),

    # --- more web-injection classes ---
    OffRule("nuclei-cve", lambda f: f.web,
            "The site answers: active scan with CVE / known-exploited templates "
            "(nuclei).",
            {"profile": "cve"}),
    OffRule("dalfox", lambda f: f.web and (f.dynamic or f.scripts),
            "Dynamic pages or client scripts: testing for XSS (dalfox).",
            {"profile": "detect"}),
    OffRule("ghauri", lambda f: f.web and (f.dynamic or f.api),
            "Dynamic pages or an API: a second, faster SQL injection test (ghauri).",
            {"profile": "detect"}),
    OffRule("sstimap", lambda f: f.web and f.dynamic,
            "Dynamic pages: testing for server-side template injection (SSTImap).",
            {"profile": "detect"}),
    OffRule("crlfuzz", lambda f: f.web and f.dynamic,
            "Dynamic pages: testing for CRLF/header injection (crlfuzz).",
            {"profile": "detect"}),
    OffRule("wfuzz", lambda f: f.web,
            "The site answers: active web fuzzing (wfuzz; needs your wordlist).",
            {"profile": "paths"}),
    OffRule("git-dumper", lambda f: f.git_exposed,
            "A .git directory is reachable: recover the source (git-dumper).",
            {"profile": "dump"}),

    # --- CMS exploitation ---
    OffRule("cmsmap", lambda f: bool(f.cms),
            "A CMS was recognised: a vulnerability/login scan (CMSmap).",
            {"profile": "scan"}),

    # --- credentials on more services ---
    OffRule("medusa", lambda f: f.open(21, 22, 23, 3389),
            "A login service is open: a cautious credential check "
            "(medusa; needs your wordlists).",
            {"profile": "ssh"}),
    OffRule("patator", lambda f: f.open(21, 22, 23, 3306, 5432),
            "A login/DB service is open: a flexible credential check "
            "(patator; needs your wordlists).",
            {"profile": "ssh"}),
    OffRule("nxc", lambda f: f.open(445, 5985),
            "SMB/WinRM is open: a credential spray and checks "
            "(NetExec; needs your wordlists).",
            {"profile": "smb"}),

    # --- APIs ---
    OffRule("jwt_tool", lambda f: f.api,
            "An API is exposed: JWT token attacks (jwt_tool; needs a token).",
            {"profile": "scan"}),

    # --- infrastructure ---
    OffRule("subzy", lambda f: f.web and (f.cdn or f.cloud),
            "A CDN/cloud CNAME is in play: checking for subdomain takeover (subzy).",
            {"profile": "run"}),
]


def recon_summary(evidence: list) -> list[str]:
    """Short, human-readable lines of what recon exposed: ports, paths, TLS, HTTP."""
    from ..hud.surface import build_surface  # local: keeps this module light

    rows = build_surface(evidence)
    if not rows:
        return ["nothing exposed was found during recon."]
    lines = []
    for r in rows:
        extra = f"   {r.note}" if r.note else ""
        lines.append(f"{r.kind:<5} {r.key:<7} {r.value}{extra}".rstrip())
    return lines


def plan(facts: Facts, tools: dict) -> list[tuple[str, str]]:
    """What the offensive brain WOULD try, given the recon facts and the
    offensive tools available. Used for the preview the person confirms."""
    return [(r.tool, r.reason) for r in OFFENSIVE_RULES
            if r.tool in tools and r.when(facts)]


class OffensiveBrain(Brain):
    """Picks offensive modules from the recon findings (passed in at build time).

    `recon_evidence` is the evidence collected during recon; the offensive run
    starts with an empty store, so the facts come from there, while the store's
    own evidence only tells us which offensive tool already ran.
    """

    def __init__(self, recon_evidence: list) -> None:
        self.facts = Facts(recon_evidence)
        self.max_steps = len(OFFENSIVE_RULES) + 1

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        ran = {ev.tool for ev in evidence}
        for r in OFFENSIVE_RULES:
            if r.tool in tools and r.tool not in ran and r.when(self.facts):
                choices = tools[r.tool].param_choices()
                params = {k: v for k, v in r.params.items()
                          if v in choices.get(k, (v,))}
                return Decision("use_tool", r.tool, params=params, reason=r.reason)
        return Decision("stop", reason="No offensive module has anything left to try.",
                        conclusion=self._conclusion(evidence))

    @staticmethod
    def _conclusion(evidence: list) -> str:
        ok = sorted({ev.tool for ev in evidence if ev.status == "ok"})
        blocked = sorted({ev.tool for ev in evidence if ev.status == "blocked"})
        failed = sorted({ev.tool for ev in evidence
                         if ev.status not in ("ok", "blocked")})
        parts: list[str] = []
        if ok:
            parts.append(f"ran: {', '.join(ok)}")
        if blocked:
            parts.append(f"blocked (no sandbox or not confirmed): {', '.join(blocked)}")
        if failed:
            parts.append(f"no result from: {', '.join(failed)}")
        return "; ".join(parts) + "." if parts else "nothing to run."
