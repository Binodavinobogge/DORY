"""Configurazione dell'LLM: chi scegli e come raggiungerlo.

Ordine di priorita' (vince il primo che c'e'):
  1. argomenti passati nel codice / da riga di comando
  2. variabili d'ambiente DORY_LLM_*
  3. file `dory-llm.json` (nella cartella corrente, o indicato da DORY_LLM_CONFIG)
  4. valori di default (LM Studio locale)

Esempio di `dory-llm.json`:
    {"provider": "ollama", "model": "llama3.1"}

NON mettere chiavi API nel file se lo pubblichi: usa le variabili d'ambiente.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields
from typing import Any

ENV = {
    "provider": "DORY_LLM_PROVIDER",
    "model": "DORY_LLM_MODEL",
    "base_url": "DORY_LLM_URL",
    "api_key": "DORY_LLM_KEY",
    "timeout": "DORY_LLM_TIMEOUT",
    "temperature": "DORY_LLM_TEMPERATURE",
    "max_tokens": "DORY_LLM_MAX_TOKENS",
}


@dataclass
class LLMConfig:
    provider: str = "lmstudio"
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    timeout: float = 120.0
    temperature: float = 0.2
    max_tokens: int = 1024


def _read_file() -> dict[str, Any]:
    path = os.environ.get("DORY_LLM_CONFIG", "dory-llm.json")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: deve contenere un oggetto JSON")
    return data


def load_config(**overrides: Any) -> LLMConfig:
    cfg = LLMConfig()
    known = {f.name: f.type for f in fields(LLMConfig)}
    layers = [_read_file(),
              {k: os.environ[v] for k, v in ENV.items() if os.environ.get(v)},
              {k: v for k, v in overrides.items() if v is not None}]
    for layer in layers:
        for key, value in layer.items():
            if key not in known:
                continue
            if key == "timeout" or key == "temperature":
                value = float(value)
            elif key == "max_tokens":
                value = int(value)
            elif key == "provider":
                value = str(value).strip().lower()
            setattr(cfg, key, value)
    # se l'utente da' solo un URL, lo trattiamo come endpoint OpenAI-compatibile
    if cfg.base_url and "provider" not in {k for layer in layers for k in layer}:
        cfg.provider = "custom"
    return cfg
