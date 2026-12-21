"""I "fornitori" di LLM supportati e i client che ci parlano.

Esistono due grandi famiglie di API:

1. **OpenAI-compatibile** (`/chat/completions`): la parlano OpenAI e quasi tutti
   gli altri — Ollama, LM Studio, llama.cpp, vLLM, Groq, OpenRouter, Mistral,
   DeepSeek, Together, Gemini (endpoint compatibile)... Un solo client le copre.
2. **Anthropic** (`/v1/messages`): l'API nativa di Claude.

Aggiungere un fornitore OpenAI-compatibile = aggiungere UNA voce a `PROVIDERS`.
Solo libreria standard (urllib): nessuna dipendenza obbligatoria.
"""
from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import LLMConfig, load_config

try:
    import certifi
    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except Exception:  # certifi e' consigliato ma non obbligatorio
    _SSL_CONTEXT = ssl.create_default_context()


class LLMError(RuntimeError):
    """Errore nel parlare con l'LLM (rete, chiave, modello, risposta strana)."""


@dataclass(frozen=True)
class Provider:
    """Scheda di un fornitore: come raggiungerlo e dove trovare la chiave."""

    name: str
    kind: str                     # "openai" (compatibile) oppure "anthropic"
    base_url: str
    key_env: str | None = None    # variabile d'ambiente con la chiave (se serve)
    default_model: str | None = None
    note: str = ""


PROVIDERS: dict[str, Provider] = {p.name: p for p in [
    # --- locali (gratis, nessuna chiave, i dati restano sul tuo PC) ---
    Provider("lmstudio", "openai", "http://localhost:1234/v1",
             default_model="local-model",
             note="LM Studio: carica un modello e premi 'Start Server'."),
    Provider("ollama", "openai", "http://localhost:11434/v1",
             note="Ollama: 'ollama pull <modello>' poi usa quel nome come modello."),
    Provider("llamacpp", "openai", "http://localhost:8080/v1",
             default_model="local-model", note="llama.cpp server (llama-server)."),
    Provider("vllm", "openai", "http://localhost:8000/v1", note="vLLM server."),
    # --- cloud (serve una chiave API) ---
    Provider("anthropic", "anthropic", "https://api.anthropic.com/v1",
             key_env="ANTHROPIC_API_KEY", default_model="claude-sonnet-5-5",
             note="Claude, API nativa."),
    Provider("openai", "openai", "https://api.openai.com/v1",
             key_env="OPENAI_API_KEY"),
    Provider("gemini", "openai",
             "https://generativelanguage.googleapis.com/v1beta/openai",
             key_env="GEMINI_API_KEY", note="Google Gemini, endpoint compatibile OpenAI."),
    Provider("openrouter", "openai", "https://openrouter.ai/api/v1",
             key_env="OPENROUTER_API_KEY", note="Centinaia di modelli con una sola chiave."),
    Provider("groq", "openai", "https://api.groq.com/openai/v1",
             key_env="GROQ_API_KEY"),
    Provider("mistral", "openai", "https://api.mistral.ai/v1",
             key_env="MISTRAL_API_KEY"),
    Provider("deepseek", "openai", "https://api.deepseek.com/v1",
             key_env="DEEPSEEK_API_KEY"),
    Provider("together", "openai", "https://api.together.xyz/v1",
             key_env="TOGETHER_API_KEY"),
    # --- qualsiasi altro endpoint OpenAI-compatibile: basta dare l'URL ---
    Provider("custom", "openai", "", key_env=None,
             note="Qualsiasi server OpenAI-compatibile: imposta DORY_LLM_URL."),
]}


class LLMClient:
    """Interfaccia comune: un messaggio di sistema + uno utente -> testo."""

    def __init__(self, provider: Provider, model: str, base_url: str,
                 api_key: str | None, timeout: float, temperature: float,
                 max_tokens: int):
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def describe(self) -> str:
        return f"{self.provider.name} / {self.model} ({self.base_url})"

    def chat(self, system: str, user: str) -> str:
        raise NotImplementedError

    # --- HTTP POST JSON, con errori spiegati in modo chiaro ---
    def _post(self, url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout,
                                        context=_SSL_CONTEXT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            hint = {401: "chiave API mancante o sbagliata",
                    403: "accesso negato (chiave/permessi)",
                    404: "URL o nome del modello sbagliato",
                    429: "troppe richieste o credito esaurito"}.get(e.code, "")
            raise LLMError(f"{self.provider.name}: HTTP {e.code}"
                           f"{' - ' + hint if hint else ''}. Risposta: {body}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise LLMError(f"{self.provider.name}: non riesco a raggiungere {url} "
                           f"({e}). Il server e' acceso? L'URL e' giusto?") from None
        except json.JSONDecodeError:
            raise LLMError(f"{self.provider.name}: la risposta non e' JSON.") from None


class OpenAICompatibleClient(LLMClient):
    """OpenAI, Ollama, LM Studio, Groq, OpenRouter, Gemini, Mistral, ..."""

    def chat(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = self._post(f"{self.base_url}/chat/completions", payload, headers)
        try:
            return body["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"{self.provider.name}: risposta inattesa: "
                           f"{json.dumps(body)[:300]}") from None


class AnthropicClient(LLMClient):
    """Claude tramite l'API nativa Messages."""

    API_VERSION = "2023-06-01"

    def chat(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "temperature": self.temperature,
        }
        headers = {"x-api-key": self.api_key or "",
                   "anthropic-version": self.API_VERSION}
        body = self._post(f"{self.base_url}/messages", payload, headers)
        try:
            return "".join(b.get("text", "") for b in body["content"]
                           if b.get("type") == "text")
        except (KeyError, TypeError):
            raise LLMError(f"anthropic: risposta inattesa: {json.dumps(body)[:300]}") from None


_CLIENTS = {"openai": OpenAICompatibleClient, "anthropic": AnthropicClient}


def make_client(config: LLMConfig | None = None, **overrides: Any) -> LLMClient:
    """Crea il client giusto a partire dalla configurazione.

    `overrides` (provider, model, base_url, api_key, ...) vincono su tutto il resto.
    """
    cfg = config or load_config(**overrides)
    provider = PROVIDERS.get(cfg.provider)
    if provider is None:
        raise LLMError(f"Fornitore sconosciuto '{cfg.provider}'. "
                       f"Scegli tra: {', '.join(PROVIDERS)}")

    base_url = cfg.base_url or provider.base_url
    if not base_url:
        raise LLMError(f"'{provider.name}' ha bisogno di un URL: imposta DORY_LLM_URL.")

    model = cfg.model or provider.default_model
    if not model:
        raise LLMError(f"Manca il nome del modello per '{provider.name}': imposta "
                       f"DORY_LLM_MODEL (es. il nome che trovi sul sito del fornitore "
                       f"o in 'ollama list').")

    api_key = cfg.api_key or (os.environ.get(provider.key_env) if provider.key_env else None)
    if provider.key_env and not api_key:
        raise LLMError(f"Manca la chiave per '{provider.name}': imposta "
                       f"{provider.key_env} (oppure DORY_LLM_KEY).")

    return _CLIENTS[provider.kind](provider, model, base_url, api_key,
                                   cfg.timeout, cfg.temperature, cfg.max_tokens)
