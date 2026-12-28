"""RULE-BASED brain (free, no LLM, no key).

This isn't "intelligence": just if/then rules we wrote that READ the evidence
collected so far and pick the next step. EVERY tool in the catalog has its own
"if" in the table below: a tool only starts when the evidence gives a reason.

How a decision is made, each step:
  1. turn the evidence into facts (`facts.py`: open ports, CMS, HTTPS...);
  2. walk the table from the top and take the first rule whose "if" is true,
     whose tool is installed and hasn't run yet;
  3. no rule left -> stop, and say what was skipped because not installed.

Many tools do the same job (there are five wordlist scanners). They share a
`job`: once one of them has worked, the others stay on the bench. If it fails
or isn't installed, the next in line takes over.

Adding a tool to the catalog? Add its line here too (a test checks it).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .base import Brain, Decision
from .facts import Facts


@dataclass(frozen=True)
class Rule:
    tool: str
    when: Callable[[Facts], bool]       # the "if"
    reason: str                         # why, in words
    job: str = ""                       # same job = one success is enough
    params: Callable[[Facts], dict[str, Any]] = field(default=lambda f: {})


def _always(f: Facts) -> bool:
    return True


def _domain(f: Facts) -> bool:
    return f.target.is_domain


RULES: list[Rule] = [
    # ---- what is it? ------------------------------------------------------
    Rule("web_recon", _always, "First figure out what it is: web recon."),
    Rule("wpscan", lambda f: f.web and f.cms == "wordpress",
         "Spotted WordPress: digging deeper with wpscan."),
    Rule("joomscan", lambda f: f.web and f.cms == "joomla",
         "Spotted Joomla: digging deeper with joomscan."),
    Rule("droopescan", lambda f: f.web and f.cms == "drupal",
         "Spotted Drupal: digging deeper with droopescan."),
    Rule("http_paths", lambda f: f.web, "The site answers: checking the usual paths."),
    Rule("tls_info", lambda f: f.https, "It speaks HTTPS: reading the TLS certificate."),

    # ---- open ports -------------------------------------------------------
    Rule("nmap", _always, "Checking open ports and service versions with nmap.",
         job="ports", params=lambda f: {"profile": "service"}),
    Rule("naabu", _always, "No port scan yet: trying naabu.", job="ports"),
    Rule("rustscan", _always, "No port scan yet: trying rustscan.", job="ports"),
    Rule("masscan", _always, "No port scan yet: trying masscan.", job="ports"),

    # ---- the domain and its DNS -------------------------------------------
    Rule("dig", _domain, "It's a domain: reading its DNS records.", job="dns"),
    Rule("host", lambda f: f.target.is_ip or _domain(f),
         "Resolving the address with 'host'.", job="dns"),
    Rule("dnsx", _domain, "DNS records still missing: trying dnsx.", job="dns"),
    Rule("whois", lambda f: f.target.is_public,
         "Public target: checking who registered it."),
    Rule("cdncheck", lambda f: f.target.is_public,
         "Public target: is there a CDN or a cloud in front of it?"),
    Rule("asnmap", lambda f: f.target.is_public and not f.cdn and f.asn_key,
         "No CDN in front: looking up the network it belongs to.",
         params=lambda f: {"profile": "ip" if f.target.is_ip else "domain"}),
    Rule("uncover", lambda f: f.target.is_public and f.search_keys,
         "Search engine keys found: what do Shodan & co. know about it?"),
    Rule("cloud_enum", lambda f: _domain(f) and f.cloud,
         "Signs of a cloud provider: looking for public cloud assets."),
    Rule("dnsrecon", _domain, "It's a domain: enumerating its DNS.", job="dns-enum"),
    Rule("dnsenum", _domain, "DNS enumeration still missing: trying dnsenum.",
         job="dns-enum"),
    Rule("fierce", _domain, "DNS enumeration still missing: trying fierce.",
         job="dns-enum"),
    Rule("subfinder", _domain, "It's a domain: looking for subdomains.", job="subdomains"),
    Rule("amass", _domain, "Subdomains still missing: trying amass.", job="subdomains"),
    Rule("assetfinder", _domain, "Subdomains still missing: trying assetfinder.",
         job="subdomains"),
    Rule("findomain", _domain, "Subdomains still missing: trying findomain.",
         job="subdomains"),
    Rule("sublist3r", _domain, "Subdomains still missing: trying sublist3r.",
         job="subdomains"),
    Rule("theharvester", lambda f: _domain(f) and f.mail,
         "The domain handles mail: looking for public addresses and names."),

    # ---- what the website is made of ----------------------------------------
    Rule("whatweb", lambda f: f.web, "The site answers: identifying its technologies.",
         job="fingerprint"),
    Rule("httpx", lambda f: f.web, "Technologies still missing: trying httpx.",
         job="fingerprint"),
    Rule("webanalyze", lambda f: f.web, "Technologies still missing: trying webanalyze.",
         job="fingerprint"),
    Rule("cmseek", lambda f: f.web and not f.cms,
         "No CMS recognized so far: asking cmseek."),
    Rule("wafw00f", lambda f: f.web, "The site answers: is a firewall protecting it?"),
    Rule("shcheck", lambda f: f.web, "The site answers: checking its security headers."),
    Rule("gowitness", lambda f: f.web, "The site answers: taking a screenshot.",
         job="screenshot"),
    Rule("eyewitness", lambda f: f.web, "Screenshot still missing: trying eyewitness.",
         job="screenshot"),

    # ---- TLS ----------------------------------------------------------------
    Rule("tlsx", lambda f: f.https and "tls_info" not in f.worked,
         "The certificate couldn't be read the simple way: trying tlsx."),
    Rule("sslscan", lambda f: f.https, "It speaks HTTPS: checking protocols and ciphers.",
         job="ciphers"),
    Rule("sslyze", lambda f: f.https, "Ciphers still missing: trying sslyze.",
         job="ciphers"),
    Rule("testssl", lambda f: f.https and (f.weak_tls or not f.worked & {"sslscan", "sslyze"}),
         "Old TLS versions on, or ciphers still unknown: full check with testssl."),

    # ---- pages, links, parameters -------------------------------------------
    Rule("katana", lambda f: f.web, "The site answers: following its links.", job="crawl"),
    Rule("gospider", lambda f: f.web, "Links still missing: trying gospider.", job="crawl"),
    Rule("gau", lambda f: f.web and _domain(f),
         "Public site: which URLs do the archives remember?", job="archive"),
    Rule("waymore", lambda f: f.web and _domain(f),
         "Archived URLs still missing: trying waymore.", job="archive"),
    Rule("gobuster", lambda f: f.web, "Looking for pages nobody links to.", job="content"),
    Rule("ffuf", lambda f: f.web, "Hidden pages still missing: trying ffuf.", job="content"),
    Rule("feroxbuster", lambda f: f.web, "Hidden pages still missing: trying feroxbuster.",
         job="content"),
    Rule("dirsearch", lambda f: f.web, "Hidden pages still missing: trying dirsearch.",
         job="content"),
    Rule("dirb", lambda f: f.web, "Hidden pages still missing: trying dirb.", job="content"),
    Rule("linkfinder", lambda f: f.web and f.scripts,
         "The site loads JavaScript: looking for endpoints inside it."),
    Rule("paramspider", lambda f: _domain(f) and f.dynamic,
         "Dynamic public site: collecting archived parameters."),
    Rule("arjun", lambda f: f.web and f.dynamic, "Dynamic pages: looking for hidden parameters."),
    Rule("corsy", lambda f: f.web and (f.cors or f.api),
         "CORS headers or an API spotted: checking the CORS setup."),

    # ---- known problems -------------------------------------------------------
    Rule("nuclei", lambda f: f.web, "The site answers: checking for known vulnerabilities."),
    Rule("nikto", lambda f: f.web and not f.waf,
         "No firewall in the way: checking the web server with nikto."),

    # ---- network services -----------------------------------------------------
    Rule("nbtscan", lambda f: f.open(139) or (f.target.is_private and f.open(445)),
         "Windows sharing is open: asking for the NetBIOS name."),
    Rule("enum4linux", lambda f: f.open(139, 445),
         "SMB is open: enumerating the Windows/Samba host."),
    Rule("smbmap", lambda f: f.open(445), "SMB is open: listing shares and permissions.",
         job="shares"),
    Rule("smbclient", lambda f: f.open(139, 445), "Shares still missing: trying smbclient.",
         job="shares"),
    # SNMP is UDP, so the TCP scans never see it: on a local network we just ask
    Rule("onesixtyone", lambda f: f.target.is_private or f.open(161),
         "Local network: does anything answer on SNMP?"),
    Rule("snmpwalk", lambda f: f.snmp, "SNMP answers: reading what it exposes."),
    Rule("showmount", lambda f: f.open(111, 2049), "NFS is open: listing the exports."),
    Rule("ldapsearch", lambda f: f.open(389), "LDAP is open: reading its public info."),
]


class DoryBrain(Brain):
    # each tool runs once at most, plus the step that says "stop"
    max_steps = len(RULES) + 1

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        facts = Facts(evidence)
        done_jobs = {r.job for r in RULES if r.job and r.tool in facts.worked}
        missing: list[Rule] = []

        for rule in RULES:
            if (rule.tool not in tools or rule.tool in facts.ran
                    or rule.job in done_jobs or not rule.when(facts)):
                continue
            tool = tools[rule.tool]
            if tool.missing():
                missing.append(rule)
                continue
            return Decision("use_tool", rule.tool, params=self._params(rule, tool, facts),
                            reason=rule.reason)

        return Decision("stop", reason="No rule has anything left to check.",
                        conclusion=self._conclusion(facts, missing))

    @staticmethod
    def _params(rule: Rule, tool: Any, facts: Facts) -> dict[str, Any]:
        wanted = rule.params(facts)
        # say it only when it changes something: https is already the default
        if facts.scheme == "http" and not facts.target.scheme:
            wanted["scheme"] = "http"
        choices = tool.param_choices()
        return {k: v for k, v in wanted.items() if v in choices.get(k, ())}

    @staticmethod
    def _conclusion(facts: Facts, missing: list[Rule]) -> str:
        parts = [f"{len(facts.worked)} tools gave a result"]
        failed = sorted(facts.ran - facts.worked)
        if failed:
            parts.append(f"no result from: {', '.join(failed)}")
        if missing:
            parts.append("useful here but not installed: "
                         + ", ".join(r.tool for r in missing))
        return "; ".join(parts) + "."
