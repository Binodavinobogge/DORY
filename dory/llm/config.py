"""LLM config: which one you pick and how to reach it.

Priority order (the first one present wins):
  1. arguments passed in code / on the command line
  2. DORY_LLM_* environment variables
  3. a `dory-llm.json` file (in the current folder, or the one in DORY_LLM_CONFIG)
  4. defaults (local LM Studio)

Example `dory-llm.json`:
    {"provider": "ollama", "model": "llama3.1"}

DON'T put API keys in the file if you publish it: use environment variables.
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
        raise ValueError(f"{path}: must contain a JSON object")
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
    # if the user only gives a URL, treat it as an OpenAI-compatible endpoint
    if cfg.base_url and "provider" not in {k for layer in layers for k in layer}:
        cfg.provider = "custom"
    return cfg
