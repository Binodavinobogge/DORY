<div align="center">

```
  ██████╗  ██████╗ ██████╗ ██╗   ██╗               o
  ██╔══██╗██╔═══██╗██╔══██╗╚██╗ ██╔╝     |\    .-'''-. o
  ██║  ██║██║   ██║██████╔╝ ╚████╔╝      | \  /  )))  \
  ██║  ██║██║   ██║██╔══██╗  ╚██╔╝       |  >|  )))  o >
  ██████╔╝╚██████╔╝██║  ██║   ██║        | /  \  )))  /
  ╚═════╝  ╚═════╝ ╚═╝  ╚═╝   ╚═╝        |/    '-...-'
```

### `[ framework di penetration testing guidato da un LLM ]`

![python](https://img.shields.io/badge/python-3.8%2B-00ffd5?style=flat-square&logo=python&logoColor=black)
![license](https://img.shields.io/badge/license-MIT-39ff14?style=flat-square)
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

## Cos'e' DORY

**DORY** e' un framework di penetration testing con un "cervello" intercambiabile.
Gli dai un obiettivo su un bersaglio **autorizzato**; lui sceglie gli strumenti
giusti, li esegue davvero e salva ogni risultato come **prova verificabile**,
ripetendo il ciclo finche' non ha un quadro completo. Puoi usarlo in tre modi:

- come **agente autonomo**, che decide da solo il passo successivo;
- come **cassetta degli attrezzi**, lanciando un singolo strumento alla volta;
- come **piattaforma**, perche' aggiungere uno strumento nuovo e' una riga di codice.

E' scritto in **Python**, gira con la sola libreria standard (una sola dipendenza,
`certifi`) e non serve installare nulla di esotico per iniziare.

## Come funziona

```
  Obiettivo ─▶ CERVELLO (decide) ─▶ STRUMENTO (azione reale) ─▶ PROVA (salvata)
                   ▲                                                  │
                   └──────────────── osserva e ripeti ◀──────────────┘
```

Il ciclo e' sempre lo stesso: il cervello guarda le prove raccolte finora e
decide cosa fare, lo strumento esegue l'azione, la prova viene salvata, e si
ricomincia. Quando il cervello ritiene di aver capito abbastanza, si ferma e
scrive una conclusione.

## I pezzi di DORY

**Il cervello** (`dory/brain/`) decide il prossimo passo. Tre versioni, stessa
interfaccia, si scambiano senza toccare il resto:

- `fake` — prova tutti gli strumenti a turno (serve a collaudare il ciclo);
- `rule` — regole `if/else` sulle prove (es. "se trovo WordPress, lancio wpscan"), gratis e senza modelli;
- `llm` — un vero LLM ragiona come un pentester, sceglie strumenti **e** parametri e decide quando fermarsi.

Il collegamento al modello sta in `dory/llm/`: funziona con **qualsiasi LLM** —
Claude, OpenAI, Gemini, Groq, OpenRouter, Mistral, DeepSeek, Together, oppure
**in locale e gratis** con Ollama, LM Studio o llama.cpp. Ogni risposta del
modello viene **validata** prima di essere eseguita (`dory/brain/validate.py`):
se è sbagliata, DORY gli chiede di correggersi. Si configura con argomenti,
con le variabili `DORY_LLM_*`, oppure con un file `dory-llm.json`.

**Gli strumenti** (`dory/tools/`) sono le azioni reali. **60+ strumenti** di
ricognizione ed enumerazione: 3 scritti in Python (sola lettura, girano sempre)
e tanti comandi esterni (nmap, nuclei, whatweb, subfinder, nikto, sslscan,
enum4linux…) avvolti in modo sicuro. Se un comando non e' installato, DORY lo
salta senza bloccarsi. Il cervello non scrive mai comandi liberi: puo' solo
scegliere tra "profili" definiti da noi, quindi niente sorprese.

**Le prove** (`dory/evidence.py`, `dory/db.py`). Ogni azione diventa una prova
con tutto il contesto (cosa, su cosa, quando, output grezzo). Due modi di
salvarle, stessa interfaccia:

- **file JSONL** — una prova per riga, facile da leggere a mano;
- **database SQLite** — interrogabile ("tutte le run su questo host", "quante in
  errore?") e condiviso tra piu' agenti.

**Il report** (`dory/report.py`) trasforma le prove di una run in un documento
**Markdown** leggibile — sintesi in alto, poi il dettaglio di ogni azione — da
file o dal database.

**La dashboard web** (`dory/web/`) mostra tutto nel browser: elenco delle run,
dettaglio delle prove, report. E' in **sola lettura** e gira solo sul tuo
computer (`127.0.0.1`).

**Il multi-agente** (`dory/multi.py`) lancia piu' agenti in parallelo su piu'
bersagli, ognuno con la sua run nello stesso database.

**La sandbox** (`dory/sandbox/`) esegue i comandi con il miglior isolamento
disponibile — bubblewrap, poi firejail, poi limiti di CPU/memoria — e ti dice
**sempre** quale ha usato, senza fingere sicurezza che non c'e'.

**I moduli offensivi** (`dory/offensive/`) sono la parte "attiva" (brute-force,
injection) e stanno dietro un doppio lucchetto: vedi la sezione sicurezza.

## Avvio rapido (serve solo Python)

```bash
pip install -r requirements.txt

# banner + menu interattivo: scrivi il numero e premi invio
python -m dory

# un singolo strumento
python examples/run_tool.py web_recon scanme.nmap.org
python examples/run_tool.py nmap scanme.nmap.org profile=service

# l'agente autonomo (cervello a regole, gratis)
python examples/run_agent_rules.py scanme.nmap.org

# report Markdown dall'ultima run
python examples/make_report.py
```

Il menu di `python -m dory` fa le stesse cose senza ricordarsi i comandi:
agente finto, a regole o con un LLM, un singolo strumento, elenco degli
strumenti installati, fornitori LLM, report e dashboard. Prima di toccare un
bersaglio te lo chiede e vuole la conferma che sei autorizzato. Le run finiscono
in `dory.db`. Se l'input non e' un terminale (script, CI) o con `DORY_NO_MENU=1`
stampa solo l'elenco dei comandi.

> `scanme.nmap.org` e' l'host che il progetto Nmap mette a disposizione apposta
> per le prove. Anche `127.0.0.1` (il tuo PC) va bene. Non scansionare host di
> terzi senza autorizzazione.

All'avvio DORY stampa il suo banner. Se ti da' fastidio (log, script, CI)
spegnilo con `DORY_NO_BANNER=1`; con `NO_COLOR=1` resta ma senza colori.

### Con un cervello LLM

```bash
python -m dory.llm providers              # elenco dei fornitori supportati

# modello locale via Ollama / LM Studio (nessuna chiave, gratis)
python examples/run_agent_llm.py scanme.nmap.org --provider ollama --model llama3.1
```

Invece degli argomenti puoi usare le variabili `DORY_LLM_PROVIDER`,
`DORY_LLM_MODEL`, `DORY_LLM_URL`, `DORY_LLM_KEY`, oppure copiare
`dory-llm.example.json` in `dory-llm.json` (escluso da git: niente chiavi nel
repo). Verifica il collegamento con `python -m dory.llm check`.

### Prove su database + dashboard web

```bash
# salva le prove in SQLite invece che in file JSONL
python examples/run_agent_db.py scanme.nmap.org

# apri la dashboard (sola lettura, solo sul tuo computer)
python -m dory.web --db dory.db        # poi vai su http://127.0.0.1:8787

# report Markdown direttamente dal database
python examples/make_report_db.py
```

### Piu' agenti in parallelo

```bash
python examples/run_multi_agent.py scanme.nmap.org 127.0.0.1 example.com
```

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

## Sicurezza: come DORY resta uno strumento legittimo

DORY e' pensato per il pentest **autorizzato**, e il codice lo impone, non solo
la documentazione:

- **Il catalogo automatico fa solo ricognizione.** Niente brute-force, injection
  o exploit tra gli strumenti che l'agente puo' lanciare da solo.
- **Nessun comando libero.** Gli strumenti esterni girano come lista di argomenti
  (mai shell), e il cervello puo' scegliere solo tra profili predefiniti.
- **I moduli offensivi sono opt-in e con due lucchetti.** Brute-force e injection
  (`dory/offensive/`) partono solo se:
  1. fai opt-in esplicito con `DORY_OFFENSIVE=1`, **e**
  2. il bersaglio e' scritto in un file di **scope** (`dory-scope.txt`): host,
     dominio o rete di cui hai l'autorizzazione.

  Senza entrambe le cose non esistono nemmeno. E girano **sempre** dentro la
  sandbox. C'e' anche un'immagine Docker dedicata (`Dockerfile.offensive`).

```bash
export DORY_OFFENSIVE=1
cp dory-scope.example.txt dory-scope.txt   # scrivici i TUOI host autorizzati
python examples/run_offensive.py <host-nello-scope>
```

## Test

```bash
python -m unittest discover -s tests -v
```

## Licenza

MIT — vedi [LICENSE](LICENSE).
