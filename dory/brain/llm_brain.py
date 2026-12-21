"""Cervello LLM: un vero RAGIONATORE (metodo ReAct), collegabile a QUALSIASI LLM.

Un LLM (rete neurale gia' addestrata = machine learning) fa da motore di
ragionamento. Ad ogni passo gli diamo: l'obiettivo, il menu' degli strumenti
CON i loro parametri ammessi, e TUTTE le prove raccolte finora (in dettaglio).
Lui ragiona e risponde con un JSON: un pensiero, poi l'azione (quale strumento
+ quali parametri) oppure lo stop con una conclusione.

Quale LLM? Lo decidi tu (vedi `dory/llm/`): Claude, OpenAI, Gemini, Groq,
OpenRouter, Mistral, DeepSeek, oppure locale con Ollama / LM Studio / llama.cpp.

Sicurezza: la risposta del modello passa SEMPRE dal validatore
(`brain/validate.py`) prima di diventare un'azione. Se non e' valida, il modello
riceve l'elenco degli errori e puo' correggersi; se continua a sbagliare, DORY
si ferma invece di eseguire qualcosa di non controllato.
"""
from __future__ import annotations

from ..llm import LLMClient, make_client
from .base import Brain, Decision
from .validate import InvalidDecision, parse_decision

SYSTEM_PROMPT = """Sei il cervello di DORY, un agente di penetration test che opera
SOLO su bersagli autorizzati. Lavori col metodo "ragiona poi agisci".

Ad ogni turno ricevi: l'obiettivo, l'elenco degli strumenti con i loro parametri
ammessi, e tutte le prove raccolte finora. Devi scegliere il PROSSIMO passo utile.

Regole:
- Usa SOLO gli strumenti elencati; non inventarne altri.
- Puoi impostare i parametri SOLO tra quelli ammessi per quello strumento.
- Non ripetere uno strumento con gli stessi parametri se l'hai gia' fatto, a meno
  che un nuovo indizio lo giustifichi.
- Ragiona in modo metodico: prima capire cos'e' il bersaglio, poi approfondire in
  base a cio' che emerge (es. tecnologie trovate, porte aperte).
- Fermati quando l'obiettivo e' ragionevolmente raggiunto o non ci sono passi utili.

Rispondi SOLO con un oggetto JSON valido, senza testo attorno:
{"thought": "<il tuo ragionamento>", "action": "use_tool", "tool": "<nome>", "params": {}, "reason": "<motivo breve>"}
oppure, per fermarti:
{"thought": "<ragionamento>", "action": "stop", "reason": "<motivo>", "conclusion": "<riassunto di cio' che hai scoperto>"}"""


class LLMBrain(Brain):
    """Cervello che chiede la prossima mossa a un LLM a tua scelta.

        LLMBrain()                                    # config da env / dory-llm.json
        LLMBrain(provider="ollama", model="llama3.1")
        LLMBrain(client=un_client_gia_pronto)
    """

    def __init__(self, client: LLMClient | None = None, max_retries: int = 2,
                 **llm_options):
        self.client = client or make_client(**llm_options)
        self.max_retries = max_retries

    # comodi per stampare quale modello si sta usando
    @property
    def base_url(self) -> str:
        return self.client.base_url

    @property
    def model(self) -> str:
        return self.client.model

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        user_msg = self._build_user_message(objective, tools, evidence)
        for attempt in range(self.max_retries + 1):
            answer = self.client.chat(SYSTEM_PROMPT, user_msg)
            try:
                return parse_decision(answer, tools)
            except InvalidDecision as e:
                print(f"[DORY] risposta dell'LLM scartata (tentativo {attempt + 1}): {e}")
                if attempt == self.max_retries:
                    return Decision(
                        action="stop",
                        reason=(f"Risposta dell'LLM non valida dopo {attempt + 1} "
                                f"tentativi: {e}"),
                        conclusion="Nessuna azione eseguita: DORY esegue solo "
                                   "decisioni validate.")
                # gli rimandiamo la sua risposta con gli errori, perche' si corregga
                user_msg = (f"{user_msg}\n\nLa tua risposta precedente era:\n"
                            f"{answer[:1500]}\n\nNON VALIDA per questi motivi:\n- "
                            + "\n- ".join(e.errors)
                            + "\n\nRiprova: rispondi SOLO con un oggetto JSON valido.")
        raise AssertionError("non raggiungibile")

    # --- descrive la situazione all'LLM, in dettaglio ---
    def _build_user_message(self, objective: str, tools: dict, evidence: list) -> str:
        righe_tool = []
        for name, t in tools.items():
            ph = t.param_help()
            par = ("; parametri: " + ", ".join(f"{k} ({v})" for k, v in ph.items())) if ph else "; nessun parametro"
            righe_tool.append(f"- {name}: {t.description}{par}")
        menu = "\n".join(righe_tool)

        if evidence:
            blocchi = []
            for ev in evidence:
                extra = self._dettaglio(ev)
                blocchi.append(f"- {ev.tool} (params={ev.params}) -> {ev.status}: {ev.summary}{extra}")
            prove = "\n".join(blocchi)
        else:
            prove = "(nessuna prova ancora)"

        return (f"OBIETTIVO: {objective}\n\n"
                f"STRUMENTI DISPONIBILI:\n{menu}\n\n"
                f"PROVE RACCOLTE FINORA:\n{prove}\n\n"
                f"Qual e' il prossimo passo? Rispondi solo con il JSON.")

    def _dettaglio(self, ev) -> str:
        """Aggiunge qualche dato concreto dalla prova, in forma compatta."""
        d = ev.data or {}
        pezzi = []
        if d.get("technologies"):
            pezzi.append("tecnologie=" + ", ".join(d["technologies"]))
        if d.get("status_code"):
            pezzi.append(f"status={d['status_code']}")
        if d.get("stdout"):
            out = " ".join(d["stdout"].split())[:300]
            pezzi.append(f"output='{out}'")
        return ("\n    " + " | ".join(pezzi)) if pezzi else ""
