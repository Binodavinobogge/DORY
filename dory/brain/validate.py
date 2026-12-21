"""Il "controllo passaporti": nessuna decisione dell'LLM viene eseguita
senza essere stata validata qui.

L'LLM scrive testo; quel testo puo' essere sbagliato, inventato o manipolato
(es. da una pagina web che contiene istruzioni nascoste). Per questo la
sicurezza sta nel CODICE, non nel prompt:

- la risposta deve essere un oggetto JSON con i campi giusti;
- `action` puo' essere solo "use_tool" o "stop";
- lo strumento deve esistere nel catalogo caricato;
- i parametri devono essere tra quelli ammessi dallo strumento, con valori
  semplici (testo breve, numero, vero/falso) e, se lo strumento li elenca, tra
  i valori consentiti;
- il BERSAGLIO non e' mai scelto dall'LLM: lo fissa chi lancia DORY.

Se qualcosa non va, `validate_decision` restituisce la lista degli errori, e il
cervello puo' chiedere all'LLM di correggersi.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .base import Decision

ACTIONS = {"use_tool", "stop"}
MAX_TEXT = 2000        # taglio per thought/reason/conclusion
MAX_PARAM_LEN = 100    # un parametro non e' un romanzo


class InvalidDecision(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def extract_json(text: str) -> dict[str, Any]:
    """Trova il primo oggetto JSON nel testo (anche dentro ```json ... ```)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # modelli "reasoning"
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise InvalidDecision(["la risposta non contiene un oggetto JSON valido"])


def _text(value: Any) -> str:
    return str(value)[:MAX_TEXT] if value is not None else ""


def validate_decision(obj: dict[str, Any], tools: dict) -> Decision:
    """Controlla l'oggetto e lo trasforma in una Decision. Solleva InvalidDecision."""
    errors: list[str] = []
    action = obj.get("action")
    if action not in ACTIONS:
        raise InvalidDecision([f"'action' deve essere 'use_tool' o 'stop', non {action!r}"])

    if action == "stop":
        return Decision(action="stop", thought=_text(obj.get("thought")),
                        reason=_text(obj.get("reason")) or "Il modello ha deciso di fermarsi.",
                        conclusion=_text(obj.get("conclusion")))

    name = obj.get("tool")
    if not isinstance(name, str) or name not in tools:
        raise InvalidDecision([f"strumento {name!r} inesistente: usa uno di quelli elencati"])
    tool = tools[name]

    params = obj.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise InvalidDecision(["'params' deve essere un oggetto JSON ({} se vuoto)"])

    allowed = set(tool.param_help())
    choices = tool.param_choices()
    clean: dict[str, Any] = {}
    for key, value in params.items():
        if key not in allowed:
            errors.append(f"parametro '{key}' non ammesso per {name}"
                          f" (ammessi: {', '.join(sorted(allowed)) or 'nessuno'})")
            continue
        if isinstance(value, bool) or isinstance(value, (int, float)):
            pass
        elif isinstance(value, str):
            if len(value) > MAX_PARAM_LEN:
                errors.append(f"parametro '{key}' troppo lungo")
                continue
        else:
            errors.append(f"parametro '{key}' deve essere testo, numero o vero/falso")
            continue
        if key in choices and str(value) not in choices[key]:
            errors.append(f"valore {value!r} non ammesso per '{key}'"
                          f" (scegli tra: {', '.join(choices[key])})")
            continue
        clean[key] = value

    if errors:
        raise InvalidDecision(errors)
    return Decision(action="use_tool", tool=name, params=clean,
                    reason=_text(obj.get("reason")), thought=_text(obj.get("thought")))


def parse_decision(text: str, tools: dict) -> Decision:
    """Testo grezzo dell'LLM -> Decision validata (o InvalidDecision)."""
    return validate_decision(extract_json(text), tools)
