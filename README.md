<div align="center">

```
    ██████╗  ██████╗ ██████╗ ██╗   ██╗
    ██╔══██╗██╔═══██╗██╔══██╗╚██╗ ██╔╝
    ██║  ██║██║   ██║██████╔╝ ╚████╔╝
    ██║  ██║██║   ██║██╔══██╗  ╚██╔╝
    ██████╔╝╚██████╔╝██║  ██║   ██║
    ╚═════╝  ╚═════╝ ╚═╝  ╚═╝   ╚═╝
```

### `[ LLM-driven penetration testing framework ]`

![python](https://img.shields.io/badge/python-3.8%2B-00ffd5?style=flat-square&logo=python&logoColor=black)
![license](https://img.shields.io/badge/license-MIT-39ff14?style=flat-square)
![status](https://img.shields.io/badge/status-MVP%20v0.1-ff2e97?style=flat-square)
![use](https://img.shields.io/badge/use-authorized%20targets%20only-ff0033?style=flat-square)

</div>

---

> ```
> ╔══════════════════════════════════════════════════════════════╗
> ║  [!] SOLO USO AUTORIZZATO / AUTHORIZED USE ONLY              ║
> ║  Usa DORY SOLO su sistemi di cui hai permesso esplicito:     ║
> ║  i tuoi, laboratori, CTF, bug bounty nel loro scope.         ║
> ║  Usarlo su sistemi di terzi senza autorizzazione e' illegale.║
> ╚══════════════════════════════════════════════════════════════╝
> ```

**DORY** e' un framework di penetration testing guidato da un "cervello"
intercambiabile. Riceve un obiettivo su un bersaglio **autorizzato**, sceglie
gli strumenti, li esegue e salva ogni risultato come **prova verificabile**,
ripetendo il ciclo finche' non ha un quadro completo.

## Come funziona

```
  Obiettivo ─▶ CERVELLO (decide) ─▶ STRUMENTO (azione reale) ─▶ PROVA (salvata)
                   ▲                                                  │
                   └──────────────── osserva e ripeti ◀──────────────┘
```

- **Cervello** (`dory/brain/`): decide il prossimo passo. Tre versioni, stessa
  interfaccia, intercambiabili:
  - `fake` — prova tutti gli strumenti (per testare il ciclo);
  - `rule` — regole `if/else` sulle prove raccolte;
  - `llm` — un LLM (OpenAI/LM Studio/Ollama…) ragiona come un vero pentester.
- **Strumenti** (`dory/tools/`): le azioni reali. **60+ strumenti** di
  ricognizione ed enumerazione: 3 scritti in Python (sola lettura) e tanti
  comandi esterni via `CommandTool` (nmap, nuclei, whatweb, subfinder, nikto,
  sslscan, enum4linux…). Solo recon/scansione: niente brute-force o exploit
  attivi nel catalogo automatico.
- **Prove** (`dory/evidence.py`, `dory/db.py`): ogni azione diventa una prova.
  Due modi di salvarle, stessa interfaccia: file JSONL (ispezionabile a mano) o
  **database SQLite** (interrogabile, condiviso tra piu' agenti).
- **Agente** (`dory/agent.py`): il ciclo `decidi → esegui → salva → ripeti`.
- **Report** (`dory/report.py`): trasforma le prove di una run in un report
  Markdown leggibile (sintesi + dettaglio di ogni azione), da file o da database.
- **Dashboard** (`dory/web/`): una pagina web (sola lettura, solo locale) per
  sfogliare run, prove e report dal browser.
- **Multi-agente** (`dory/multi.py`): piu' agenti in parallelo su piu' bersagli.
- **Sandbox** (`dory/sandbox/`): esegue i comandi col miglior isolamento
  disponibile (bubblewrap → firejail → limiti di risorse), dicendo quale ha usato.
- **Moduli offensivi** (`dory/offensive/`): brute-force/injection **opt-in**,
  dietro un guardiano (scope autorizzato) e **sempre** dentro la sandbox.

## Avvio rapido (serve solo Python)

```bash
pip install -r requirements.txt

# un singolo strumento
python examples/run_tool.py web_recon scanme.nmap.org
python examples/run_tool.py nmap scanme.nmap.org profile=service

# l'agente autonomo (cervello a regole, gratis)
python examples/run_agent_rules.py scanme.nmap.org

# genera un report leggibile (Markdown) dall'ultima run di prove
python examples/make_report.py
```

### Database SQLite + dashboard web

```bash
# salva le prove in un database SQLite invece che in file JSONL
python examples/run_agent_db.py scanme.nmap.org

# apri la dashboard (sola lettura, solo sul tuo computer)
python -m dory.web --db dory.db        # poi vai su http://127.0.0.1:8787

# report Markdown direttamente dal database
python examples/make_report_db.py
```

### Piu' agenti in parallelo

```bash
# un agente per bersaglio, tutti insieme; una run per bersaglio nel database
python examples/run_multi_agent.py scanme.nmap.org 127.0.0.1 example.com
```

### Moduli offensivi (opt-in, autorizzati, in sandbox)

> I moduli offensivi (brute-force, injection) partono **solo** su bersagli di
> cui hai l'autorizzazione. Servono DUE passaggi espliciti:

```bash
# 1) opt-in esplicito
export DORY_OFFENSIVE=1

# 2) metti i bersagli autorizzati in un file di scope
cp dory-scope.example.txt dory-scope.txt   # poi scrivici i TUOI host

# ora i moduli offensivi esistono, ma toccano solo cio' che e' nello scope
python examples/run_offensive.py <host-nel-tuo-scope>
```

Immagine Docker dedicata (bubblewrap + sqlmap/hydra isolati):
`docker build -f Dockerfile.offensive -t dory-offensive .`

### Con un cervello LLM

```bash
# esempio: modello locale via LM Studio / Ollama (nessuna chiave)
export DORY_LLM_URL="http://localhost:1234/v1"
export DORY_LLM_MODEL="il-tuo-modello"
python examples/run_agent_llm.py scanme.nmap.org
```

Funziona con qualsiasi endpoint OpenAI-compatibile (cloud o locale) cambiando
`DORY_LLM_URL`, `DORY_LLM_MODEL`, `DORY_LLM_KEY`.

## Con Docker (strumenti gia' inclusi, isolato)

```bash
docker build -t dory .
docker run --rm -v "${PWD}/evidence:/dory/evidence" dory examples/run_agent_rules.py scanme.nmap.org
```

## Aggiungere uno strumento

Una riga in `dory/tools/catalog.py`:

```python
CommandTool("whatweb", "whatweb", ["{target}"], "Identifica tecnologie web.")
```

## Roadmap

- [x] Catalogo con 60+ strumenti di ricognizione
- [x] Report Markdown dalle prove di una run
- [x] Database per le prove (SQLite, al posto dei file JSON)
- [x] Interfaccia web (dashboard)
- [x] Multi-agente in parallelo
- [x] Sandbox piu' avanzata (bubblewrap / firejail / limiti di risorse)
- [x] Moduli offensivi opt-in (brute-force, injection) in sandbox dedicata

Prossimi passi possibili: proxy MITM per intercettare il traffico, grafo delle
prove in stile ARTEX, piu' profili per i moduli offensivi.

## Licenza

MIT — vedi [LICENSE](LICENSE).
