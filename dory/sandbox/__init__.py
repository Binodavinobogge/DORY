"""Sandbox di DORY: eseguire comandi con meno privilegi possibili.

ARTEX isola ogni strumento (landlock/container). Qui facciamo una cosa simile e
PORTATILE: `run_sandboxed()` sceglie da solo il miglior isolamento disponibile
sulla macchina e dice sempre QUALE livello ha usato (niente finta sicurezza).

Scala di isolamento (dal piu' forte al piu' debole):
  1. bubblewrap (`bwrap`)  — namespace: filesystem in sola lettura, /tmp usa e
     getta, rete disattivabile. E' l'isolamento vero.
  2. firejail               — sandbox a profili, rete disattivabile.
  3. rlimit (fallback)      — nessun namespace: limitiamo CPU, memoria, numero di
     processi e dimensione dei file (modulo `resource`, solo Unix), piu' ambiente
     ripulito e sessione separata. Meglio di niente, ma NON isola la rete.

Gli strumenti OFFENSIVI (brute-force, injection) devono passare SEMPRE da qui.
"""
from .runner import (
    SandboxConfig,
    SandboxResult,
    available_backend,
    describe_backend,
    run_sandboxed,
)

__all__ = [
    "SandboxConfig", "SandboxResult", "available_backend",
    "describe_backend", "run_sandboxed",
]
