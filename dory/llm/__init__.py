"""Collegamento di DORY a QUALSIASI LLM.

Un solo punto d'ingresso: `make_client()` legge la configurazione (variabili
d'ambiente, file `dory-llm.json` o argomenti) e restituisce un "client" con un
solo metodo, `chat(system, user) -> str`. Il cervello non sa (e non deve
sapere) se dietro c'e' Claude, OpenAI, Gemini o un modello locale.

    from dory.llm import make_client
    client = make_client(provider="ollama", model="llama3.1")
    print(client.chat("Sei un assistente.", "Ciao!"))
"""
from .config import LLMConfig, load_config
from .providers import PROVIDERS, LLMClient, LLMError, make_client

__all__ = ["LLMConfig", "load_config", "PROVIDERS", "LLMClient", "LLMError",
           "make_client"]
