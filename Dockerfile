# Immagine DORY: Python + strumenti di pentest gia' installati dentro.
# Cosi' chi usa DORY non deve installare nulla a mano, ed e' tutto isolato.
FROM python:3.12-slim

# --- Strumenti esterni ---
# 1) Set "core": pacchetti sempre presenti in Debian. Se manca, il build fallisce.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git \
        bubblewrap \
        nmap masscan \
        whois dnsutils dnsenum fierce \
        nikto sslscan dirb \
        smbclient snmp onesixtyone nbtscan \
        ldap-utils nfs-common \
    && rm -rf /var/lib/apt/lists/*
# bubblewrap = backend forte per la sandbox di DORY (dory/sandbox):
# gli strumenti offensivi girano dentro namespace isolati.

# 2) Set "best-effort" apt: utili ma non sempre nei repo. Se manca, si salta
#    (|| true) senza bloccare il build; a runtime il tool dira' "non installato".
RUN apt-get update && for p in \
        whatweb wafw00f dnsrecon enum4linux smbmap ffuf gobuster amass theharvester; do \
        apt-get install -y --no-install-recommends "$p" || true; \
    done && rm -rf /var/lib/apt/lists/*

# 3) Tool in Python installabili via pip (best-effort).
RUN pip install --no-cache-dir sslyze dirsearch arjun droopescan || true

# NOTA: i tool scritti in Go/Rust (subfinder, httpx, naabu, dnsx, katana,
# nuclei, assetfinder, gau, gospider, findomain, rustscan, feroxbuster,
# webanalyze) non sono qui per tenere l'immagine leggera. Si aggiungono quando
# servono; senza di loro DORY funziona lo stesso (li salta con grazia).

WORKDIR /dory

# prima le dipendenze Python (sfrutta la cache di Docker)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# poi il codice di DORY
COPY . .

# le prove vengono salvate qui: cartella montabile da fuori
VOLUME ["/dory/evidence"]

# di default lancia l'agente a regole su un bersaglio di test autorizzato
ENTRYPOINT ["python"]
CMD ["examples/run_agent_rules.py", "scanme.nmap.org"]
