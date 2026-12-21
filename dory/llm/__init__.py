"""Connects DORY to ANY LLM.

One entry point: `make_client()` reads the config (environment variables,
a `dory-llm.json` file or arguments) and returns a "client" with a single
method, `chat(system, user) -> str`. The brain doesn't know (and shouldn't
care) whether Claude, OpenAI, Gemini or a local model is behind it.

    from dory.llm import make_client
    client = make_client(provider="ollama", model="llama3.1")
    print(client.chat("You are an assistant.", "Hi!"))
"""
from .config import LLMConfig, load_config
from .providers import PROVIDERS, LLMClient, LLMError, make_client

__all__ = ["LLMConfig", "load_config", "PROVIDERS", "LLMClient", "LLMError",
           "make_client"]
