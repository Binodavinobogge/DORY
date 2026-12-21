"""Catalogo degli strumenti di DORY.

Qui si registrano TUTTI gli strumenti disponibili. Aggiungerne uno = una riga.
Il cervello (regole o LLM) sceglie tra questi, per nome.

Due famiglie:
  1) strumenti scritti in Python (girano sempre, nessuna installazione):
     web_recon, tls_info, http_paths.
  2) strumenti esterni avvolti da CommandTool: girano solo se il binario e'
     installato; altrimenti lo strumento riporta "non installato" senza bloccare
     il ciclo. Nel Dockerfile ne installiamo un sottoinsieme; gli altri si
     possono aggiungere a piacere.

SCELTA DI SICUREZZA: il catalogo contiene SOLO strumenti di ricognizione,
enumerazione e scansione. NON inseriamo qui brute-forcer (hydra, medusa),
tool di injection attiva (sqlmap) o framework di exploitation (metasploit):
un agente autonomo non deve poter lanciare attacchi intrusivi da solo. Quei
moduli "offensivi" sono un passo futuro, da abilitare esplicitamente.
"""
from __future__ import annotations

from .base import Tool
from .command_tool import CommandTool
from .web_recon import WebReconTool
from .tls_info import TlsInfoTool
from .http_paths import HttpPathsTool

# wordlist comune usata dai tool di scoperta contenuti (presente col pacchetto dirb)
_WL = "/usr/share/wordlists/dirb/common.txt"


def default_tools(include_offensive: bool = False) -> dict[str, Tool]:
    """Catalogo di ricognizione. Con include_offensive=True aggiunge i moduli
    offensivi, MA solo se l'opt-in e' attivo (DORY_OFFENSIVE=1): altrimenti
    restano fuori. Vedi dory/offensive/."""
    tools: list[Tool] = [
        # ============ 1) Strumenti Python, sempre disponibili (sola lettura) ============
        WebReconTool(),
        TlsInfoTool(),
        HttpPathsTool(),

        # ============ 2) DNS & dominio ============
        CommandTool("dig", "dig", ["+nocmd", "{target}", "ANY", "+noall", "+answer"],
                    "Interrogazione DNS con dig (record del dominio)."),
        CommandTool("host", "host", ["{target}"],
                    "Risoluzione DNS rapida con 'host'."),
        CommandTool("whois", "whois", ["{target}"],
                    "Dati di registrazione di un dominio/IP (whois)."),
        CommandTool("dnsrecon", "dnsrecon", ["-d", "{target}"],
                    "Enumerazione DNS (dnsrecon).", timeout=180.0),
        CommandTool("dnsenum", "dnsenum", ["--nocolor", "{target}"],
                    "Enumerazione DNS e sottodomini (dnsenum).", timeout=180.0),
        CommandTool("fierce", "fierce", ["--domain", "{target}"],
                    "Scanner DNS per trovare host di un dominio (fierce).", timeout=180.0),
        CommandTool("dnsx", "dnsx", ["-silent", "-d", "{target}"],
                    "Toolkit DNS veloce di ProjectDiscovery (dnsx)."),

        # ============ 3) Sottodomini / OSINT ============
        CommandTool("sublist3r", "sublist3r", ["-d", "{target}"],
                    "Enumerazione sottodomini da fonti pubbliche (sublist3r).", timeout=180.0),
        CommandTool("subfinder", "subfinder", ["-silent", "-d", "{target}"],
                    "Scoperta passiva di sottodomini (subfinder).", timeout=180.0),
        CommandTool("amass", "amass", ["enum", "-passive", "-d", "{target}"],
                    "Mappatura passiva della superficie di attacco (amass).", timeout=300.0),
        CommandTool("assetfinder", "assetfinder", ["--subs-only", "{target}"],
                    "Trova domini e sottodomini collegati (assetfinder)."),
        CommandTool("findomain", "findomain", ["-t", "{target}"],
                    "Enumerazione sottodomini veloce (findomain).", timeout=180.0),
        CommandTool("theharvester", "theHarvester", ["-d", "{target}", "-b", "all"],
                    "OSINT: email, host e nomi da fonti pubbliche (theHarvester).", timeout=300.0),

        # ============ 4) Porte / rete ============
        CommandTool(
            "nmap", "nmap", ["-Pn", "-F", "{target}"],
            "Scansione porte con nmap. Profili: fast (porte comuni), "
            "full (tutte le porte), service (rileva versioni dei servizi).",
            profiles={
                "fast": ["-Pn", "-F", "{target}"],
                "full": ["-Pn", "-p-", "{target}"],
                "service": ["-Pn", "-sV", "-F", "{target}"],
            },
            timeout=300.0),
        CommandTool("masscan", "masscan", ["-p1-1000", "{target}", "--rate", "1000"],
                    "Scanner di porte molto veloce (masscan; richiede privilegi).", timeout=300.0),
        CommandTool("rustscan", "rustscan", ["-a", "{target}"],
                    "Scanner di porte veloce, poi passa a nmap (rustscan).", timeout=300.0),
        CommandTool("naabu", "naabu", ["-silent", "-host", "{target}"],
                    "Scanner di porte di ProjectDiscovery (naabu).", timeout=300.0),
        CommandTool("nbtscan", "nbtscan", ["{target}"],
                    "Scansione nomi NetBIOS (nbtscan)."),

        # ============ 5) Fingerprint web (tecnologie, WAF) ============
        CommandTool("whatweb", "whatweb", ["--color=never", "{target}"],
                    "Identifica le tecnologie di un sito web (whatweb)."),
        CommandTool("wafw00f", "wafw00f", ["{target}"],
                    "Rileva la presenza di un WAF (firewall applicativo)."),
        CommandTool("httpx", "httpx",
                    ["-silent", "-title", "-status-code", "-tech-detect", "-u", "{target}"],
                    "Sonda HTTP: stato, titolo, tecnologie (httpx di ProjectDiscovery)."),
        CommandTool("webanalyze", "webanalyze", ["-host", "{target}"],
                    "Identifica tecnologie web stile Wappalyzer (webanalyze)."),

        # ============ 6) Scoperta contenuti / crawling ============
        CommandTool("gobuster", "gobuster", ["dir", "-u", "{target}", "-w", _WL, "-q"],
                    "Scoperta di directory/file via dizionario (gobuster).", timeout=300.0),
        CommandTool("ffuf", "ffuf", ["-u", "{target}/FUZZ", "-w", _WL, "-s"],
                    "Fuzzing di percorsi web (ffuf).", timeout=300.0),
        CommandTool("dirb", "dirb", ["{target}"],
                    "Scoperta di contenuti web via dizionario (dirb).", timeout=300.0),
        CommandTool("dirsearch", "dirsearch", ["-u", "{target}", "-q"],
                    "Scoperta di percorsi web (dirsearch).", timeout=300.0),
        CommandTool("feroxbuster", "feroxbuster", ["-u", "{target}", "-w", _WL, "--silent"],
                    "Scoperta ricorsiva di contenuti web (feroxbuster).", timeout=300.0),
        CommandTool("katana", "katana", ["-silent", "-u", "{target}"],
                    "Crawler web veloce (katana di ProjectDiscovery).", timeout=180.0),
        CommandTool("gospider", "gospider", ["-s", "{target}", "-q"],
                    "Crawler/spider web (gospider).", timeout=180.0),

        # ============ 7) URL noti / parametri ============
        CommandTool("gau", "gau", ["{target}"],
                    "Raccoglie URL noti da archivi pubblici (getallurls).", timeout=180.0),
        CommandTool("arjun", "arjun", ["-u", "{target}"],
                    "Scopre parametri HTTP nascosti (arjun).", timeout=180.0),
        CommandTool("paramspider", "paramspider", ["-d", "{target}"],
                    "Trova parametri da URL archiviati (paramspider).", timeout=180.0),

        # ============ 8) Vulnerabilità / CMS ============
        CommandTool("nikto", "nikto", ["-host", "{target}", "-ask", "no"],
                    "Scanner di problemi noti su web server (nikto).", timeout=600.0),
        CommandTool("nuclei", "nuclei", ["-silent", "-u", "{target}"],
                    "Scanner a template per vulnerabilità note (nuclei).", timeout=600.0),
        CommandTool("wpscan", "wpscan", ["--url", "{target}", "--no-banner"],
                    "Scanner per siti WordPress (wpscan).", timeout=300.0),
        CommandTool("joomscan", "joomscan", ["--url", "{target}"],
                    "Scanner per siti Joomla (joomscan).", timeout=300.0),
        CommandTool("droopescan", "droopescan", ["scan", "drupal", "-u", "{target}"],
                    "Scanner per Drupal/altri CMS (droopescan).", timeout=300.0),
        CommandTool("cmseek", "cmseek", ["-u", "{target}"],
                    "Rileva e analizza il CMS di un sito (cmseek).", timeout=300.0),

        # ============ 9) TLS/SSL ============
        CommandTool("sslscan", "sslscan", ["{target}"],
                    "Analizza cifrari e configurazione TLS/SSL (sslscan)."),
        CommandTool("sslyze", "sslyze", ["{target}"],
                    "Analisi approfondita della configurazione TLS (sslyze).", timeout=180.0),
        CommandTool("testssl", "testssl", ["{target}"],
                    "Controllo completo di TLS/SSL (testssl.sh).", timeout=300.0),

        # ============ 10) Servizi di rete (SMB / SNMP / LDAP / NFS) ============
        CommandTool("enum4linux", "enum4linux", ["-a", "{target}"],
                    "Enumerazione di host Windows/Samba (enum4linux).", timeout=300.0),
        CommandTool("smbmap", "smbmap", ["-H", "{target}"],
                    "Elenca condivisioni SMB e permessi (smbmap).", timeout=180.0),
        CommandTool("smbclient", "smbclient", ["-L", "{target}", "-N"],
                    "Elenca condivisioni SMB (smbclient, accesso anonimo)."),
        CommandTool("snmpwalk", "snmpwalk", ["-v", "2c", "-c", "public", "{target}"],
                    "Interroga SNMP con community 'public' (snmpwalk).", timeout=180.0),
        CommandTool("onesixtyone", "onesixtyone", ["{target}"],
                    "Scanner di community SNMP (onesixtyone)."),
        CommandTool("showmount", "showmount", ["-e", "{target}"],
                    "Elenca gli export NFS di un host (showmount)."),
        CommandTool("ldapsearch", "ldapsearch", ["-x", "-H", "ldap://{target}", "-s", "base"],
                    "Interrogazione LDAP anonima di base (ldapsearch)."),

        # ============ 11) Screenshot & recon visuale ============
        CommandTool("gowitness", "gowitness", ["single", "--url", "{target}"],
                    "Screenshot di pagine web (gowitness).", timeout=180.0),
        CommandTool("eyewitness", "eyewitness", ["--single", "{target}", "--web", "--no-prompt"],
                    "Screenshot e report visuale di siti (EyeWitness).", timeout=180.0),

        # ============ 12) Infrastruttura: ASN / CDN / cloud / motori ============
        CommandTool("asnmap", "asnmap", ["-silent", "-d", "{target}"],
                    "Trova i range IP (ASN) legati a un dominio/azienda (asnmap)."),
        CommandTool("cdncheck", "cdncheck", ["-silent", "-i", "{target}"],
                    "Rileva se un host sta dietro CDN/WAF/cloud (cdncheck)."),
        CommandTool("cloud_enum", "cloud_enum", ["-k", "{target}"],
                    "Cerca asset cloud pubblici (AWS/Azure/GCP) per keyword (cloud_enum).",
                    timeout=300.0),
        CommandTool("uncover", "uncover", ["-silent", "-q", "{target}"],
                    "Trova host esposti via motori tipo Shodan/Censys (uncover; servono chiavi)."),

        # ============ 13) TLS (dati in massa) ============
        CommandTool("tlsx", "tlsx", ["-silent", "-u", "{target}"],
                    "Raccoglie dati dai certificati TLS su larga scala (tlsx)."),

        # ============ 14) Config web & analisi JavaScript ============
        CommandTool("shcheck", "shcheck", ["{target}"],
                    "Controlla gli header di sicurezza HTTP (shcheck)."),
        CommandTool("corsy", "corsy", ["-u", "{target}"],
                    "Cerca configurazioni CORS deboli (corsy).", timeout=180.0),
        CommandTool("linkfinder", "linkfinder", ["-i", "{target}", "-o", "cli"],
                    "Estrae endpoint/URL nascosti dentro i file JavaScript (LinkFinder).",
                    timeout=180.0),

        # ============ 15) URL archiviati (altra fonte) ============
        CommandTool("waymore", "waymore", ["-i", "{target}", "-mode", "U"],
                    "Raccoglie URL storici da piu' archivi (waymore).", timeout=300.0),
    ]
    catalog = {t.name: t for t in tools}
    if include_offensive:
        from ..offensive import offensive_tools  # import locale: evita cicli
        catalog.update(offensive_tools())
    return catalog
