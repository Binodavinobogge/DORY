"""The "passport check": no LLM decision runs without being validated here.

The LLM writes text; that text can be wrong, made up or manipulated (e.g. by a
web page with hidden instructions in it). That's why safety lives in the CODE,
not in the prompt:

- the answer must be a JSON object with the right fields;
- `action` can only be "use_tool" or "stop";
- the tool must exist in the loaded catalog;
- params must be among the ones the tool allows, with simple values (short
  text, number, true/false) and, if the tool lists them, among the allowed
  values;
- the TARGET is never picked by the LLM: whoever launches DORY sets it.

If something is off, `validate_decision` raises with the list of errors, and
the brain can ask the LLM to fix it.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .base import Decision

ACTIONS = {"use_tool", "stop"}
MAX_TEXT = 2000        # cap for thought/reason/conclusion
MAX_PARAM_LEN = 100    # a param is not a novel


class InvalidDecision(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def extract_json(text: str) -> dict[str, Any]:
    """Finds the first JSON object in the text (also inside ```json ... ```)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # "reasoning" models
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
    raise InvalidDecision(["the answer does not contain a valid JSON object"])


def _text(value: Any) -> str:
    return str(value)[:MAX_TEXT] if value is not None else ""


def validate_decision(obj: dict[str, Any], tools: dict) -> Decision:
    """Checks the object and turns it into a Decision. Raises InvalidDecision."""
    errors: list[str] = []
    action = obj.get("action")
    if action not in ACTIONS:
        raise InvalidDecision([f"'action' must be 'use_tool' or 'stop', not {action!r}"])

    if action == "stop":
        return Decision(action="stop", thought=_text(obj.get("thought")),
                        reason=_text(obj.get("reason")) or "The model decided to stop.",
                        conclusion=_text(obj.get("conclusion")))

    name = obj.get("tool")
    if not isinstance(name, str) or name not in tools:
        raise InvalidDecision([f"tool {name!r} does not exist: use one of the listed ones"])
    tool = tools[name]

    params = obj.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise InvalidDecision(["'params' must be a JSON object ({} if empty)"])

    allowed = set(tool.param_help())
    choices = tool.param_choices()
    clean: dict[str, Any] = {}
    for key, value in params.items():
        if key not in allowed:
            errors.append(f"param '{key}' is not allowed for {name}"
                          f" (allowed: {', '.join(sorted(allowed)) or 'none'})")
            continue
        if isinstance(value, bool) or isinstance(value, (int, float)):
            pass
        elif isinstance(value, str):
            if len(value) > MAX_PARAM_LEN:
                errors.append(f"param '{key}' is too long")
                continue
        else:
            errors.append(f"param '{key}' must be text, a number or true/false")
            continue
        if key in choices and str(value) not in choices[key]:
            errors.append(f"value {value!r} is not allowed for '{key}'"
                          f" (pick one of: {', '.join(choices[key])})")
            continue
        clean[key] = value

    if errors:
        raise InvalidDecision(errors)
    return Decision(action="use_tool", tool=name, params=clean,
                    reason=_text(obj.get("reason")), thought=_text(obj.get("thought")))


def parse_decision(text: str, tools: dict) -> Decision:
    """Raw LLM text -> validated Decision (or InvalidDecision)."""
    return validate_decision(extract_json(text), tools)
