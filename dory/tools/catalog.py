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

from .base import Tool
from .command_tool import CommandTool
from .web_recon import WebReconTool
from .tls_info import TlsInfoTool
from .http_paths import HttpPathsTool

# common wordlist used by the content discovery tools (ships with the dirb package)
_WL = "/usr/share/wordlists/dirb/common.txt"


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
        CommandTool("dig", "dig", ["+nocmd", "{target}", "ANY", "+noall", "+answer"],
                    "DNS lookup with dig (the domain's records)."),
        CommandTool("host", "host", ["{target}"],
                    "Quick DNS resolution with 'host'."),
        CommandTool("whois", "whois", ["{target}"],
                    "Registration data for a domain/IP (whois)."),
        CommandTool("dnsrecon", "dnsrecon", ["-d", "{target}"],
                    "DNS enumeration (dnsrecon).", timeout=180.0),
        CommandTool("dnsenum", "dnsenum", ["--nocolor", "{target}"],
                    "DNS and subdomain enumeration (dnsenum).", timeout=180.0),
        CommandTool("fierce", "fierce", ["--domain", "{target}"],
                    "DNS scanner to find a domain's hosts (fierce).", timeout=180.0),
        CommandTool("dnsx", "dnsx", ["-silent", "-d", "{target}"],
                    "Fast DNS toolkit by ProjectDiscovery (dnsx)."),

        # ============ 3) Subdomains / OSINT ============
        CommandTool("sublist3r", "sublist3r", ["-d", "{target}"],
                    "Subdomain enumeration from public sources (sublist3r).", timeout=180.0),
        CommandTool("subfinder", "subfinder", ["-silent", "-d", "{target}"],
                    "Passive subdomain discovery (subfinder).", timeout=180.0),
        CommandTool("amass", "amass", ["enum", "-passive", "-d", "{target}"],
                    "Passive attack surface mapping (amass).", timeout=300.0),
        CommandTool("assetfinder", "assetfinder", ["--subs-only", "{target}"],
                    "Finds related domains and subdomains (assetfinder)."),
        CommandTool("findomain", "findomain", ["-t", "{target}"],
                    "Fast subdomain enumeration (findomain).", timeout=180.0),
        CommandTool("theharvester", "theHarvester", ["-d", "{target}", "-b", "all"],
                    "OSINT: emails, hosts and names from public sources (theHarvester).", timeout=300.0),

        # ============ 4) Ports / network ============
        CommandTool(
            "nmap", "nmap", ["-Pn", "-F", "{target}"],
            "Port scan with nmap. Profiles: fast (common ports), "
            "full (all ports), service (detects service versions).",
            profiles={
                "fast": ["-Pn", "-F", "{target}"],
                "full": ["-Pn", "-p-", "{target}"],
                "service": ["-Pn", "-sV", "-F", "{target}"],
            },
            timeout=300.0),
        CommandTool("masscan", "masscan", ["-p1-1000", "{target}", "--rate", "1000"],
                    "Very fast port scanner (masscan; needs privileges).", timeout=300.0),
        CommandTool("rustscan", "rustscan", ["-a", "{target}"],
                    "Fast port scanner that hands off to nmap (rustscan).", timeout=300.0),
        CommandTool("naabu", "naabu", ["-silent", "-host", "{target}"],
                    "Port scanner by ProjectDiscovery (naabu).", timeout=300.0),
        CommandTool("nbtscan", "nbtscan", ["{target}"],
                    "NetBIOS name scan (nbtscan)."),

        # ============ 5) Web fingerprinting (technologies, WAF) ============
        CommandTool("whatweb", "whatweb", ["--color=never", "{target}"],
                    "Identifies a website's technologies (whatweb)."),
        CommandTool("wafw00f", "wafw00f", ["{target}"],
                    "Detects a WAF (web application firewall)."),
        CommandTool("httpx", "httpx",
                    ["-silent", "-title", "-status-code", "-tech-detect", "-u", "{target}"],
                    "HTTP probe: status, title, technologies (httpx by ProjectDiscovery)."),
        CommandTool("webanalyze", "webanalyze", ["-host", "{target}"],
                    "Wappalyzer-style web technology detection (webanalyze)."),

        # ============ 6) Content discovery / crawling ============
        CommandTool("gobuster", "gobuster", ["dir", "-u", "{target}", "-w", _WL, "-q"],
                    "Directory/file discovery with a wordlist (gobuster).", timeout=300.0),
        CommandTool("ffuf", "ffuf", ["-u", "{target}/FUZZ", "-w", _WL, "-s"],
                    "Web path fuzzing (ffuf).", timeout=300.0),
        CommandTool("dirb", "dirb", ["{target}"],
                    "Web content discovery with a wordlist (dirb).", timeout=300.0),
        CommandTool("dirsearch", "dirsearch", ["-u", "{target}", "-q"],
                    "Web path discovery (dirsearch).", timeout=300.0),
        CommandTool("feroxbuster", "feroxbuster", ["-u", "{target}", "-w", _WL, "--silent"],
                    "Recursive web content discovery (feroxbuster).", timeout=300.0),
        CommandTool("katana", "katana", ["-silent", "-u", "{target}"],
                    "Fast web crawler (katana by ProjectDiscovery).", timeout=180.0),
        CommandTool("gospider", "gospider", ["-s", "{target}", "-q"],
                    "Web crawler/spider (gospider).", timeout=180.0),

        # ============ 7) Known URLs / parameters ============
        CommandTool("gau", "gau", ["{target}"],
                    "Collects known URLs from public archives (getallurls).", timeout=180.0),
        CommandTool("arjun", "arjun", ["-u", "{target}"],
                    "Discovers hidden HTTP parameters (arjun).", timeout=180.0),
        CommandTool("paramspider", "paramspider", ["-d", "{target}"],
                    "Finds parameters in archived URLs (paramspider).", timeout=180.0),

        # ============ 8) Vulnerabilities / CMS ============
        CommandTool("nikto", "nikto", ["-host", "{target}", "-ask", "no"],
                    "Scanner for known web server issues (nikto).", timeout=600.0),
        CommandTool("nuclei", "nuclei", ["-silent", "-u", "{target}"],
                    "Template-based scanner for known vulnerabilities (nuclei).", timeout=600.0),
        CommandTool("wpscan", "wpscan", ["--url", "{target}", "--no-banner"],
                    "Scanner for WordPress sites (wpscan).", timeout=300.0),
        CommandTool("joomscan", "joomscan", ["--url", "{target}"],
                    "Scanner for Joomla sites (joomscan).", timeout=300.0),
        CommandTool("droopescan", "droopescan", ["scan", "drupal", "-u", "{target}"],
                    "Scanner for Drupal and other CMSs (droopescan).", timeout=300.0),
        CommandTool("cmseek", "cmseek", ["-u", "{target}"],
                    "Detects and analyzes a site's CMS (cmseek).", timeout=300.0),

        # ============ 9) TLS/SSL ============
        CommandTool("sslscan", "sslscan", ["{target}"],
                    "Analyzes TLS/SSL ciphers and configuration (sslscan)."),
        CommandTool("sslyze", "sslyze", ["{target}"],
                    "In-depth TLS configuration analysis (sslyze).", timeout=180.0),
        CommandTool("testssl", "testssl", ["{target}"],
                    "Full TLS/SSL check (testssl.sh).", timeout=300.0),

        # ============ 10) Network services (SMB / SNMP / LDAP / NFS) ============
        CommandTool("enum4linux", "enum4linux", ["-a", "{target}"],
                    "Windows/Samba host enumeration (enum4linux).", timeout=300.0),
        CommandTool("smbmap", "smbmap", ["-H", "{target}"],
                    "Lists SMB shares and permissions (smbmap).", timeout=180.0),
        CommandTool("smbclient", "smbclient", ["-L", "{target}", "-N"],
                    "Lists SMB shares (smbclient, anonymous access)."),
        CommandTool("snmpwalk", "snmpwalk", ["-v", "2c", "-c", "public", "{target}"],
                    "Queries SNMP with the 'public' community (snmpwalk).", timeout=180.0),
        CommandTool("onesixtyone", "onesixtyone", ["{target}"],
                    "SNMP community scanner (onesixtyone)."),
        CommandTool("showmount", "showmount", ["-e", "{target}"],
                    "Lists a host's NFS exports (showmount)."),
        CommandTool("ldapsearch", "ldapsearch", ["-x", "-H", "ldap://{target}", "-s", "base"],
                    "Basic anonymous LDAP query (ldapsearch)."),

        # ============ 11) Screenshots & visual recon ============
        CommandTool("gowitness", "gowitness", ["single", "--url", "{target}"],
                    "Web page screenshots (gowitness).", timeout=180.0),
        CommandTool("eyewitness", "eyewitness", ["--single", "{target}", "--web", "--no-prompt"],
                    "Screenshots and a visual report of sites (EyeWitness).", timeout=180.0),

        # ============ 12) Infrastructure: ASN / CDN / cloud / search engines ============
        CommandTool("asnmap", "asnmap", ["-silent", "-d", "{target}"],
                    "Finds the IP ranges (ASN) tied to a domain/company (asnmap)."),
        CommandTool("cdncheck", "cdncheck", ["-silent", "-i", "{target}"],
                    "Detects whether a host sits behind a CDN/WAF/cloud (cdncheck)."),
        CommandTool("cloud_enum", "cloud_enum", ["-k", "{target}"],
                    "Looks for public cloud assets (AWS/Azure/GCP) by keyword (cloud_enum).",
                    timeout=300.0),
        CommandTool("uncover", "uncover", ["-silent", "-q", "{target}"],
                    "Finds exposed hosts via engines like Shodan/Censys (uncover; needs keys)."),

        # ============ 13) TLS (bulk data) ============
        CommandTool("tlsx", "tlsx", ["-silent", "-u", "{target}"],
                    "Collects TLS certificate data at scale (tlsx)."),

        # ============ 14) Web config & JavaScript analysis ============
        CommandTool("shcheck", "shcheck", ["{target}"],
                    "Checks HTTP security headers (shcheck)."),
        CommandTool("corsy", "corsy", ["-u", "{target}"],
                    "Looks for weak CORS configurations (corsy).", timeout=180.0),
        CommandTool("linkfinder", "linkfinder", ["-i", "{target}", "-o", "cli"],
                    "Extracts hidden endpoints/URLs from JavaScript files (LinkFinder).",
                    timeout=180.0),

        # ============ 15) Archived URLs (another source) ============
        CommandTool("waymore", "waymore", ["-i", "{target}", "-mode", "U"],
                    "Collects historical URLs from several archives (waymore).", timeout=300.0),
    ]
    catalog = {t.name: t for t in tools}
    if include_offensive:
        from ..offensive import offensive_tools  # local import: avoids an import cycle
        catalog.update(offensive_tools())
    return catalog
