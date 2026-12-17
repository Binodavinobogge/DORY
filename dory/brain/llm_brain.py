"""Cervello LLM: un vero RAGIONATORE (metodo ReAct).

Un LLM (rete neurale gia' addestrata = machine learning) fa da motore di
ragionamento. Ad ogni passo gli diamo: l'obiettivo, il menu' degli strumenti
CON i loro parametri ammessi, e TUTTE le prove raccolte finora (in dettaglio).
Lui ragiona e risponde con un JSON: un pensiero, poi l'azione (quale strumento
+ quali parametri) oppure lo stop con una conclusione.

E' "articolato" perche':
- legge l'intero stato (non due regole fisse) e sceglie di conseguenza;
- sceglie anche i PARAMETRI (es. il profilo di nmap), non solo lo strumento;
- evita di ripetere cio' che ha gia' fatto;
- decide DA SOLO quando l'obiettivo e' raggiunto e scrive una conclusione.

Parla il protocollo OpenAI-compatibile: va con LM Studio/Ollama in locale e con
i servizi cloud, cambiando solo URL/modello/chiave (variabili d'ambiente).
"""
from __future__ import annotations

import json
import os
import ssl
import urllib.request

from .base import Brain, Decision

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CONTEXT = ssl.create_default_context()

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
    def __init__(self, base_url: str | None = None, model: str | None = None,
                 api_key: str | None = None, timeout: float = 90.0):
        self.base_url = (base_url or os.environ.get("DORY_LLM_URL",
                         "http://localhost:1234/v1")).rstrip("/")
        self.model = model or os.environ.get("DORY_LLM_MODEL", "local-model")
        self.api_key = api_key or os.environ.get("DORY_LLM_KEY", "not-needed")
        self.timeout = timeout

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        user_msg = self._build_user_message(objective, tools, evidence)
        answer = self._ask_llm(user_msg)
        return self._parse(answer, tools)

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

    # --- chiama l'LLM (protocollo OpenAI-compatibile) ---
    def _ask_llm(self, user_msg: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CONTEXT) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"Non riesco a contattare l'LLM su {self.base_url}. "
                               f"Dettaglio: {type(e).__name__}: {e}")

    # --- trasforma la risposta JSON in una Decision, filtrando i parametri ---
    def _parse(self, answer: str, tools: dict) -> Decision:
        start, end = answer.find("{"), answer.rfind("}")
        if start == -1 or end == -1:
            return Decision(action="stop", reason="Risposta non in JSON",
                            conclusion=answer[:200])
        try:
            obj = json.loads(answer[start:end + 1])
        except json.JSONDecodeError:
            return Decision(action="stop", reason="JSON non valido",
                            conclusion=answer[start:end + 1][:200])

        thought = obj.get("thought", "")
        if obj.get("action") == "use_tool":
            tool_name = obj.get("tool")
            if tool_name not in tools:
                return Decision(action="stop", thought=thought,
                                reason=f"Strumento inesistente: {tool_name}")
            # teniamo SOLO i parametri ammessi da quello strumento (sicurezza)
            ammessi = set(tools[tool_name].param_help())
            params = {k: v for k, v in (obj.get("params") or {}).items() if k in ammessi}
            return Decision(action="use_tool", tool=tool_name, params=params,
                            reason=obj.get("reason", ""), thought=thought)
        return Decision(action="stop", thought=thought,
                        reason=obj.get("reason", "L'LLM ha deciso di fermarsi."),
                        conclusion=obj.get("conclusion", ""))
