"""DORY's tool catalog.

EVERY available tool is registered here. Adding one = one line.
The brain (rules or LLM) picks among these, by name.

Two families:
  1) tools written in Python (always run, nothing to install):
     web_recon, tls_info, http_paths.
  2) external tools wrapped by CommandTool: they only run if the binary is
     installed; otherwise the tool reports "not installed" without breaking
     the loop. The Dockerfile installs a subset; you can add the rest as you
     like.

SAFETY CHOICE: this catalog holds ONLY recon, enumeration and scanning tools.
We do NOT put brute-forcers (hydra, medusa), active injection tools (sqlmap)
or exploitation frameworks (metasploit) here: an autonomous agent must not be
able to launch intrusive attacks on its own. Those "offensive" modules live in
dory/offensive/ and have to be enabled explicitly.
"""
from __future__ import annotations

import os

from .base import Tool
from .command_tool import CommandTool
from .web_recon import WebReconTool
from .tls_info import TlsInfoTool
from .http_paths import HttpPathsTool

# common wordlist used by the content discovery tools (ships with the dirb package)
_WL_PATHS = ("/usr/share/wordlists/dirb/common.txt",      # Kali
             "/usr/share/dirb/wordlists/common.txt",      # Debian / Ubuntu
             "/usr/share/seclists/Discovery/Web-Content/common.txt")
_WL = next((p for p in _WL_PATHS if os.path.exists(p)), _WL_PATHS[0])

# Tools that exit with 0 when all went well. Any other code means they didn't do
# the job (wrong version, missing key...), and the brain can try another one.
_STRICT = {
    "nmap", "naabu", "rustscan", "masscan", "dig", "host", "dnsx", "dnsrecon",
    "dnsenum", "fierce", "subfinder", "amass", "assetfinder", "findomain",
    "sublist3r", "whatweb", "httpx", "webanalyze", "katana", "gospider", "gau",
    "waymore", "gobuster", "ffuf", "feroxbuster", "dirsearch", "dirb", "gowitness",
    "smbmap", "smbclient", "asnmap", "uncover",
}


def default_tools(include_offensive: bool = False) -> dict[str, Tool]:
    """Recon catalog. With include_offensive=True it adds the offensive
    modules, BUT only if the opt-in is on (DORY_OFFENSIVE=1): otherwise they
    stay out. See dory/offensive/."""
    tools: list[Tool] = [
        # ============ 1) Python tools, always available (read-only) ============
        WebReconTool(),
        TlsInfoTool(),
        HttpPathsTool(),

        # ============ 2) DNS & domain ============
        CommandTool("dig", "dig", ["+noall", "+answer", "+time=5", "+tries=1",
                              "{domain}", "A", "{domain}", "AAAA", "{domain}", "MX",
                              "{domain}", "NS", "{domain}", "TXT"],
                    "DNS lookup with dig (the domain's records)."),
        CommandTool("host", "host", ["{host}"],
                    "Quick DNS resolution with 'host'."),
        CommandTool("whois", "whois", ["{host}"],
                    "Registration data for a domain/IP (whois)."),
        CommandTool("dnsrecon", "dnsrecon", ["-d", "{domain}"],
                    "DNS enumeration (dnsrecon).", timeout=180.0),
        CommandTool("dnsenum", "dnsenum", ["--nocolor", "{domain}"],
                    "DNS and subdomain enumeration (dnsenum).", timeout=180.0),
        CommandTool("fierce", "fierce", ["--domain", "{domain}"],
                    "DNS scanner to find a domain's hosts (fierce).", timeout=180.0),
        CommandTool("dnsx", "dnsx", ["-silent", "-a", "-resp"],
                    "Fast DNS toolkit by ProjectDiscovery (dnsx).", stdin="{host}\n"),

        # ============ 3) Subdomains / OSINT ============
        CommandTool("sublist3r", "sublist3r", ["-d", "{domain}"],
                    "Subdomain enumeration from public sources (sublist3r).", timeout=180.0),
        CommandTool("subfinder", "subfinder", ["-silent", "-d", "{domain}"],
                    "Passive subdomain discovery (subfinder).", timeout=180.0),
        CommandTool("amass", "amass", ["enum", "-passive", "-d", "{domain}"],
                    "Passive attack surface mapping (amass).", timeout=300.0),
        CommandTool("assetfinder", "assetfinder", ["--subs-only", "{domain}"],
                    "Finds related domains and subdomains (assetfinder)."),
        CommandTool("findomain", "findomain", ["-t", "{domain}"],
                    "Fast subdomain enumeration (findomain).", timeout=180.0),
        CommandTool("theharvester", "theHarvester", ["-d", "{domain}", "-b", "all"],
                    "OSINT: emails, hosts and names from public sources (theHarvester).", timeout=300.0,
                    aliases=("theharvester",)),

        # ============ 4) Ports / network ============
        CommandTool(
            "nmap", "nmap", ["-Pn", "-F", "{host}"],
            "Port scan with nmap. Profiles: fast (common ports), "
            "full (all ports), service (detects service versions).",
            profiles={
                "fast": ["-Pn", "-F", "{host}"],
                "full": ["-Pn", "-p-", "{host}"],
                "service": ["-Pn", "-sV", "-F", "{host}"],
            },
            timeout=300.0),
        CommandTool("masscan", "masscan", ["-p1-1000", "{ip}", "--rate", "1000"],
                    "Very fast port scanner (masscan; needs privileges).", timeout=300.0),
        CommandTool("rustscan", "rustscan", ["-a", "{host}"],
                    "Fast port scanner that hands off to nmap (rustscan).", timeout=300.0),
        CommandTool("naabu", "naabu", ["-silent", "-host", "{host}"],
                    "Port scanner by ProjectDiscovery (naabu).", timeout=300.0),
        CommandTool("nbtscan", "nbtscan", ["{ip}"],
                    "NetBIOS name scan (nbtscan)."),

        # ============ 5) Web fingerprinting (technologies, WAF) ============
        CommandTool("whatweb", "whatweb", ["--color=never", "{url}"],
                    "Identifies a website's technologies (whatweb)."),
        CommandTool("wafw00f", "wafw00f", ["{url}"],
                    "Detects a WAF (web application firewall)."),
        CommandTool("httpx", "httpx",
                    ["-silent", "-title", "-status-code", "-tech-detect", "-u", "{url}"],
                    "HTTP probe: status, title, technologies (httpx by ProjectDiscovery)."),
        CommandTool("webanalyze", "webanalyze", ["-host", "{url}"],
                    "Wappalyzer-style web technology detection (webanalyze)."),

        # ============ 6) Content discovery / crawling ============
        CommandTool("gobuster", "gobuster", ["dir", "-u", "{url}", "-w", _WL, "-q"],
                    "Directory/file discovery with a wordlist (gobuster).", timeout=300.0,
                    files=(_WL,)),
        CommandTool("ffuf", "ffuf", ["-u", "{url}/FUZZ", "-w", _WL, "-s"],
                    "Web path fuzzing (ffuf).", timeout=300.0, files=(_WL,)),
        CommandTool("dirb", "dirb", ["{url}", _WL, "-S"],
                    "Web content discovery with a wordlist (dirb).", timeout=300.0,
                    files=(_WL,)),
        CommandTool("dirsearch", "dirsearch", ["-u", "{url}", "-q"],
                    "Web path discovery (dirsearch).", timeout=300.0),
        CommandTool("feroxbuster", "feroxbuster", ["-u", "{url}", "-w", _WL, "--silent",
                                                    "--no-state"],
                    "Recursive web content discovery (feroxbuster).", timeout=300.0,
                    files=(_WL,)),
        CommandTool("katana", "katana", ["-silent", "-u", "{url}"],
                    "Fast web crawler (katana by ProjectDiscovery).", timeout=180.0),
        CommandTool("gospider", "gospider", ["-s", "{url}", "-q"],
                    "Web crawler/spider (gospider).", timeout=180.0),

        # ============ 7) Known URLs / parameters ============
        CommandTool("gau", "gau", ["{domain}"],
                    "Collects known URLs from public archives (getallurls).", timeout=180.0),
        CommandTool("arjun", "arjun", ["-u", "{url}"],
                    "Discovers hidden HTTP parameters (arjun).", timeout=180.0),
        CommandTool("paramspider", "paramspider", ["-d", "{domain}"],
                    "Finds parameters in archived URLs (paramspider).", timeout=180.0),

        # ============ 8) Vulnerabilities / CMS ============
        CommandTool("nikto", "nikto", ["-host", "{url}", "-ask", "no"],
                    "Scanner for known web server issues (nikto).", timeout=600.0),
        CommandTool("nuclei", "nuclei", ["-silent", "-u", "{url}"],
                    "Template-based scanner for known vulnerabilities (nuclei).", timeout=600.0),
        CommandTool("wpscan", "wpscan", ["--url", "{url}", "--no-banner"],
                    "Scanner for WordPress sites (wpscan).", timeout=300.0),
        CommandTool("joomscan", "joomscan", ["--url", "{url}"],
                    "Scanner for Joomla sites (joomscan).", timeout=300.0),
        CommandTool("droopescan", "droopescan", ["scan", "drupal", "-u", "{url}"],
                    "Scanner for Drupal and other CMSs (droopescan).", timeout=300.0),
        CommandTool("cmseek", "cmseek", ["-u", "{url}", "--batch"],
                    "Detects and analyzes a site's CMS (cmseek).", timeout=300.0),

        # ============ 9) TLS/SSL ============
        CommandTool("sslscan", "sslscan", ["{hostport}"],
                    "Analyzes TLS/SSL ciphers and configuration (sslscan)."),
        CommandTool("sslyze", "sslyze", ["{hostport}"],
                    "In-depth TLS configuration analysis (sslyze).", timeout=180.0),
        CommandTool("testssl", "testssl", ["--warnings", "batch", "--color", "0", "{hostport}"],
                    "Full TLS/SSL check (testssl.sh).", timeout=300.0,
                    aliases=("testssl.sh",)),

        # ============ 10) Network services (SMB / SNMP / LDAP / NFS) ============
        CommandTool("enum4linux", "enum4linux", ["-a", "{host}"],
                    "Windows/Samba host enumeration (enum4linux).", timeout=300.0),
        CommandTool("smbmap", "smbmap", ["-H", "{host}"],
                    "Lists SMB shares and permissions (smbmap).", timeout=180.0),
        CommandTool("smbclient", "smbclient", ["-L", "{host}", "-N"],
                    "Lists SMB shares (smbclient, anonymous access)."),
        CommandTool("snmpwalk", "snmpwalk", ["-v", "2c", "-c", "public", "{host}"],
                    "Queries SNMP with the 'public' community (snmpwalk).", timeout=180.0),
        CommandTool("onesixtyone", "onesixtyone", ["{ip}"],
                    "SNMP community scanner (onesixtyone)."),
        CommandTool("showmount", "showmount", ["-e", "{host}"],
                    "Lists a host's NFS exports (showmount)."),
        CommandTool("ldapsearch", "ldapsearch", ["-x", "-H", "ldap://{host}", "-s", "base",
                                                  "-b", "", "+"],
                    "Basic anonymous LDAP query (ldapsearch)."),

        # ============ 11) Screenshots & visual recon ============
        CommandTool("gowitness", "gowitness", ["scan", "single", "--url", "{url}"],
                    "Web page screenshots (gowitness).", timeout=180.0),
        CommandTool("eyewitness", "eyewitness", ["--single", "{url}", "--web", "--no-prompt"],
                    "Screenshots and a visual report of sites (EyeWitness).", timeout=180.0),

        # ============ 12) Infrastructure: ASN / CDN / cloud / search engines ============
        CommandTool("asnmap", "asnmap", ["-silent", "-d", "{domain}"],
                    "Finds the IP ranges (ASN) tied to a domain or an IP (asnmap).",
                    profiles={"domain": ["-silent", "-d", "{domain}"],
                              "ip": ["-silent", "-i", "{host}"]}),
        CommandTool("cdncheck", "cdncheck", ["-silent", "-resp", "-nc", "-i", "{host}"],
                    "Detects whether a host sits behind a CDN/WAF/cloud (cdncheck)."),
        CommandTool("cloud_enum", "cloud_enum", ["-k", "{domain}"],
                    "Looks for public cloud assets (AWS/Azure/GCP) by keyword (cloud_enum).",
                    timeout=300.0),
        CommandTool("uncover", "uncover", ["-silent", "-q", "{host}"],
                    "Finds exposed hosts via engines like Shodan/Censys (uncover; needs keys)."),

        # ============ 13) TLS (bulk data) ============
        CommandTool("tlsx", "tlsx", ["-silent", "-u", "{hostport}"],
                    "Collects TLS certificate data at scale (tlsx)."),

        # ============ 14) Web config & JavaScript analysis ============
        CommandTool("shcheck", "shcheck", ["{url}"],
                    "Checks HTTP security headers (shcheck).", aliases=("shcheck.py",)),
        CommandTool("corsy", "corsy", ["-u", "{url}"],
                    "Looks for weak CORS configurations (corsy).", timeout=180.0,
                    aliases=("corsy.py",)),
        CommandTool("linkfinder", "linkfinder", ["-i", "{url}", "-d", "-o", "cli"],
                    "Extracts hidden endpoints/URLs from JavaScript files (LinkFinder).",
                    timeout=180.0, aliases=("linkfinder.py",)),

        # ============ 15) Archived URLs (another source) ============
        CommandTool("waymore", "waymore", ["-i", "{domain}", "-mode", "U"],
                    "Collects historical URLs from several archives (waymore).", timeout=300.0),
    ]
    for t in tools:
        if t.name in _STRICT:
            t.strict = True
    catalog = {t.name: t for t in tools}
    if include_offensive:
        from ..offensive import offensive_tools  # local import: avoids an import cycle
        catalog.update(offensive_tools())
    return catalog
