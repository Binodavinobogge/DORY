# DORY image: Python + pentest tools already installed inside.
# This way DORY users don't install anything by hand, and it's all isolated.
FROM python:3.12-slim

# --- External tools ---
# 1) "core" set: packages always present in Debian. If one is missing, the build fails.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates git \
        bubblewrap \
        nmap masscan \
        whois dnsutils dnsenum fierce \
        nikto sslscan dirb \
        smbclient snmp onesixtyone nbtscan \
        ldap-utils nfs-common \
    && rm -rf /var/lib/apt/lists/*
# bubblewrap = strong backend for DORY's sandbox (dory/sandbox):
# offensive tools run inside isolated namespaces.

# 2) apt "best-effort" set: handy but not always in the repos. If missing, it's
#    skipped (|| true) without breaking the build; at runtime the tool says "not installed".
RUN apt-get update && for p in \
        whatweb wafw00f dnsrecon enum4linux smbmap ffuf gobuster amass theharvester testssl.sh; do \
        apt-get install -y --no-install-recommends "$p" || true; \
    done && rm -rf /var/lib/apt/lists/*

# 3) Python tools installable via pip (best-effort).
#    One at a time: if one doesn't install, the others still do.
RUN for p in sslyze dirsearch arjun shcheck waymore wafw00f; do \
        pip install --no-cache-dir "$p" || true; \
    done

# NOTE: the Go/Rust tools (subfinder, httpx, naabu, dnsx, katana, nuclei,
# assetfinder, gau, gospider, findomain, rustscan, feroxbuster, webanalyze)
# aren't here, to keep the image light. Add them when you need them; without
# them DORY still works: it skips them and lists them at the end of the run.

WORKDIR /dory

# Python dependencies first (leverages Docker's cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# then DORY's code
COPY . .

# evidence is saved here: a folder you can mount from outside
VOLUME ["/dory/evidence"]

# by default runs the rule-based agent on an authorized test target
ENTRYPOINT ["python"]
CMD ["examples/run_agent_rules.py", "scanme.nmap.org"]
