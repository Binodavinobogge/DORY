"""python -m dory  ->  banner + i comandi principali per partire."""
from __future__ import annotations

from .banner import show_banner

COMANDI = """\
  comandi utili:
    python examples/run_agent.py <url>          agente col cervello finto (offline)
    python examples/run_agent_rules.py <host>   agente a regole
    python examples/run_agent_llm.py <host>     agente con un LLM vero
    python examples/run_tool.py <tool> <host>   un solo strumento
    python -m dory.llm providers                fornitori LLM supportati
    python -m dory.web --db dory.db             dashboard locale delle run

  DORY_NO_BANNER=1 per nascondere il banner, NO_COLOR=1 per togliere i colori.
"""


def main() -> None:
    show_banner()
    print(COMANDI)


if __name__ == "__main__":
    main()
