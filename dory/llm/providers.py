"""The supported LLM providers and the clients that talk to them.

There are two big API families:

1. **OpenAI-compatible** (`/chat/completions`): spoken by OpenAI and almost
   everyone else - Ollama, LM Studio, llama.cpp, vLLM, Groq, OpenRouter,
   Mistral, DeepSeek, Together, Gemini (compatible endpoint)... One client
   covers them all.
2. **Anthropic** (`/v1/messages`): Claude's native API.

Adding an OpenAI-compatible provider = adding ONE entry to `PROVIDERS`.
Standard library only (urllib): no required dependencies.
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
except Exception:  # certifi is recommended but not required
    _SSL_CONTEXT = ssl.create_default_context()


class LLMError(RuntimeError):
    """Something went wrong talking to the LLM (network, key, model, odd reply)."""


@dataclass(frozen=True)
class Provider:
    """A provider card: how to reach it and where to find the key."""

    name: str
    kind: str                     # "openai" (compatible) or "anthropic"
    base_url: str
    key_env: str | None = None    # environment variable holding the key (if needed)
    default_model: str | None = None
    note: str = ""


PROVIDERS: dict[str, Provider] = {p.name: p for p in [
    # --- local (free, no key, your data stays on your machine) ---
    Provider("lmstudio", "openai", "http://localhost:1234/v1",
             default_model="local-model",
             note="LM Studio: load a model and hit 'Start Server'."),
    Provider("ollama", "openai", "http://localhost:11434/v1",
             note="Ollama: 'ollama pull <model>' then use that name as the model."),
    Provider("llamacpp", "openai", "http://localhost:8080/v1",
             default_model="local-model", note="llama.cpp server (llama-server)."),
    Provider("vllm", "openai", "http://localhost:8000/v1", note="vLLM server."),
    # --- cloud (needs an API key) ---
    Provider("anthropic", "anthropic", "https://api.anthropic.com/v1",
             key_env="ANTHROPIC_API_KEY", default_model="claude-sonnet-5-5",
             note="Claude, native API."),
    Provider("openai", "openai", "https://api.openai.com/v1",
             key_env="OPENAI_API_KEY"),
    Provider("gemini", "openai",
             "https://generativelanguage.googleapis.com/v1beta/openai",
             key_env="GEMINI_API_KEY", note="Google Gemini, OpenAI-compatible endpoint."),
    Provider("openrouter", "openai", "https://openrouter.ai/api/v1",
             key_env="OPENROUTER_API_KEY", note="Hundreds of models with a single key."),
    Provider("groq", "openai", "https://api.groq.com/openai/v1",
             key_env="GROQ_API_KEY"),
    Provider("mistral", "openai", "https://api.mistral.ai/v1",
             key_env="MISTRAL_API_KEY"),
    Provider("deepseek", "openai", "https://api.deepseek.com/v1",
             key_env="DEEPSEEK_API_KEY"),
    Provider("together", "openai", "https://api.together.xyz/v1",
             key_env="TOGETHER_API_KEY"),
    # --- any other OpenAI-compatible endpoint: just give the URL ---
    Provider("custom", "openai", "", key_env=None,
             note="Any OpenAI-compatible server: set DORY_LLM_URL."),
]}


class LLMClient:
    """Common interface: one system message + one user message -> text."""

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

    # --- HTTP POST JSON, with errors explained clearly ---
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
            hint = {401: "missing or wrong API key",
                    403: "access denied (key/permissions)",
                    404: "wrong URL or model name",
                    429: "too many requests or out of credit"}.get(e.code, "")
            raise LLMError(f"{self.provider.name}: HTTP {e.code}"
                           f"{' - ' + hint if hint else ''}. Reply: {body}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise LLMError(f"{self.provider.name}: can't reach {url} "
                           f"({e}). Is the server running? Is the URL right?") from None
        except json.JSONDecodeError:
            raise LLMError(f"{self.provider.name}: the reply is not JSON.") from None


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
            raise LLMError(f"{self.provider.name}: unexpected reply: "
                           f"{json.dumps(body)[:300]}") from None


class AnthropicClient(LLMClient):
    """Claude through the native Messages API."""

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
            raise LLMError(f"anthropic: unexpected reply: {json.dumps(body)[:300]}") from None


_CLIENTS = {"openai": OpenAICompatibleClient, "anthropic": AnthropicClient}


def make_client(config: LLMConfig | None = None, **overrides: Any) -> LLMClient:
    """Builds the right client from the config.

    `overrides` (provider, model, base_url, api_key, ...) win over everything else.
    """
    cfg = config or load_config(**overrides)
    provider = PROVIDERS.get(cfg.provider)
    if provider is None:
        raise LLMError(f"Unknown provider '{cfg.provider}'. "
                       f"Pick one of: {', '.join(PROVIDERS)}")

    base_url = cfg.base_url or provider.base_url
    if not base_url:
        raise LLMError(f"'{provider.name}' needs a URL: set DORY_LLM_URL.")

    model = cfg.model or provider.default_model
    if not model:
        raise LLMError(f"No model name for '{provider.name}': set "
                       f"DORY_LLM_MODEL (e.g. the name on the provider's site "
                       f"or in 'ollama list').")

    api_key = cfg.api_key or (os.environ.get(provider.key_env) if provider.key_env else None)
    if provider.key_env and not api_key:
        raise LLMError(f"No key for '{provider.name}': set "
                       f"{provider.key_env} (or DORY_LLM_KEY).")

    return _CLIENTS[provider.kind](provider, model, base_url, api_key,
                                   cfg.timeout, cfg.temperature, cfg.max_tokens)
