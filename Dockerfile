# Immagine DORY: Python + strumenti di pentest gia' installati dentro.
# Cosi' chi usa DORY non deve installare nulla a mano, ed e' tutto isolato.
FROM python:3.12-slim

# Strumenti esterni preinstallati nell'immagine (qui si aggiungono gli altri).
RUN apt-get update && apt-get install -y --no-install-recommends \
        nmap \
        whois \
        dnsutils \
        dnsrecon \
        whatweb \
        wafw00f \
        nikto \
        sslscan \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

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
