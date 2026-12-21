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
  - `llm` — un LLM a tua scelta (Claude, OpenAI, Gemini, Ollama, LM Studio…) ragiona come un vero pentester.
- **Strumenti** (`dory/tools/`): le azioni reali. **60+ strumenti** di
  ricognizione ed enumerazione: 3 scritti in Python (sola lettura) e tanti
  comandi esterni via `CommandTool` (nmap, nuclei, whatweb, subfinder, nikto,
  sslscan, enum4linux…). Solo recon/scansione: niente brute-force o exploit
  attivi nel catalogo automatico.
- **LLM** (`dory/llm/`): il collegamento al modello che scegli tu (cloud o
  locale). Le risposte passano sempre dal validatore prima di diventare azioni.
- **Prove** (`dory/evidence.py`): ogni azione diventa una prova salvata in JSON.
- **Agente** (`dory/agent.py`): il ciclo `decidi → esegui → salva → ripeti`.
- **Report** (`dory/report.py`): trasforma le prove di una run in un report
  Markdown leggibile (sintesi + dettaglio di ogni azione).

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

### Con un cervello LLM (quello che vuoi tu)

DORY si collega a **qualsiasi LLM**: Claude, OpenAI, Gemini, Groq, OpenRouter,
Mistral, DeepSeek, Together, oppure **in locale e gratis** con Ollama, LM Studio,
llama.cpp o vLLM. Basta scegliere fornitore e modello.

```bash
python -m dory.llm providers            # elenco dei fornitori supportati

# locale, gratis, nessuna chiave (i dati restano sul tuo PC)
python examples/run_agent_llm.py scanme.nmap.org --provider ollama --model llama3.1

# Claude
export ANTHROPIC_API_KEY="..."
python examples/run_agent_llm.py scanme.nmap.org --provider anthropic

# OpenAI (o gemini, groq, openrouter, mistral, deepseek...: stessa idea)
export OPENAI_API_KEY="..."
python examples/run_agent_llm.py scanme.nmap.org --provider openai --model <nome-modello>

# qualsiasi altro server OpenAI-compatibile
python examples/run_agent_llm.py scanme.nmap.org --url http://mio-server:8000/v1 --model <nome>

# prova solo il collegamento, senza toccare nessun bersaglio
python -m dory.llm check --provider ollama --model llama3.1
```

Invece degli argomenti puoi usare le variabili `DORY_LLM_PROVIDER`,
`DORY_LLM_MODEL`, `DORY_LLM_URL`, `DORY_LLM_KEY`, oppure copiare
`dory-llm.example.json` in `dory-llm.json` (escluso da git: niente chiavi
pubblicate per sbaglio).

**Sicurezza:** l'LLM non esegue niente da solo. Ogni sua risposta passa da un
validatore (`dory/brain/validate.py`): deve essere JSON valido, usare solo
strumenti del catalogo e solo parametri/valori ammessi. Il bersaglio lo decidi
tu, mai il modello. Se la risposta non e' valida il modello riceve gli errori e
riprova; se sbaglia ancora, DORY si ferma senza eseguire nulla.

## Con Docker (strumenti gia' inclusi, isolato)

```bash
docker build -t dory .
docker run --rm -v "${PWD}/evidence:/dory/evidence" dory examples/run_agent_rules.py scanme.nmap.org
```

## Test

```bash
python -m unittest discover -s tests -v
```

Nessuna rete e nessuna chiave: le risposte degli LLM sono simulate.

## Aggiungere uno strumento

Una riga in `dory/tools/catalog.py`:

```python
CommandTool("whatweb", "whatweb", ["{target}"], "Identifica tecnologie web.")
```

## Roadmap

- [x] Catalogo con 60+ strumenti di ricognizione
- [x] Report Markdown dalle prove di una run
- [x] Collegamento a qualsiasi LLM (cloud o locale) con validazione delle decisioni
- [ ] Moduli offensivi opt-in (brute-force, injection) in sandbox dedicata
- [ ] Database per le prove (al posto dei file JSON)
- [ ] Interfaccia web (dashboard)
- [ ] Multi-agente in parallelo
- [ ] Sandbox piu' avanzata

## Licenza

MIT — vedi [LICENSE](LICENSE).
