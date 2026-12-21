"""Il motore della sandbox: sceglie il backend e lancia il comando."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any

try:  # il modulo resource esiste solo su Unix (Linux/Mac)
    import resource
except ImportError:  # pragma: no cover - Windows
    resource = None  # type: ignore


@dataclass
class SandboxConfig:
    """Come vincolare un comando."""

    allow_network: bool = True        # gli strumenti di rete ne hanno bisogno
    cpu_seconds: int = 300            # tempo CPU massimo
    memory_mb: int = 1024            # memoria massima (RLIMIT_AS)
    max_processes: int = 64          # quanti processi/thread puo' creare
    file_size_mb: int = 256          # dimensione massima dei file scritti
    read_only_root: bool = True      # (solo bwrap) filesystem di sistema in sola lettura
    workdir: str | None = None       # cartella di lavoro scrivibile


@dataclass
class SandboxResult:
    """Esito dell'esecuzione in sandbox."""

    returncode: int
    stdout: str
    stderr: str
    backend: str                      # quale isolamento e' stato usato davvero
    timed_out: bool = False
    argv: list[str] = field(default_factory=list)


def available_backend() -> str:
    """Il miglior backend disponibile su questa macchina."""
    if shutil.which("bwrap"):
        return "bubblewrap"
    if shutil.which("firejail"):
        return "firejail"
    if resource is not None:
        return "rlimit"
    return "none"


def describe_backend(backend: str | None = None) -> str:
    """Spiegazione in una riga del livello di isolamento."""
    backend = backend or available_backend()
    return {
        "bubblewrap": "namespace: filesystem in sola lettura, rete disattivabile (isolamento forte)",
        "firejail": "sandbox a profili, rete disattivabile (isolamento medio)",
        "rlimit": "limiti su CPU/memoria/processi/file, nessun isolamento di rete (fallback)",
        "none": "nessuna sandbox disponibile: esecuzione diretta",
    }.get(backend, backend)


def _rlimit_preexec(cfg: SandboxConfig):
    """Funzione eseguita nel figlio PRIMA del comando: applica i limiti (Unix)."""
    def _apply() -> None:
        os.setsid()  # sessione separata: un kill non risale al padre
        if resource is None:
            return
        _set = resource.setrlimit
        if cfg.cpu_seconds:
            _set(resource.RLIMIT_CPU, (cfg.cpu_seconds, cfg.cpu_seconds))
        if cfg.memory_mb:
            b = cfg.memory_mb * 1024 * 1024
            try:
                _set(resource.RLIMIT_AS, (b, b))
            except (ValueError, OSError):
                pass  # alcune piattaforme non lo permettono
        if cfg.max_processes:
            try:
                _set(resource.RLIMIT_NPROC, (cfg.max_processes, cfg.max_processes))
            except (ValueError, OSError):
                pass
        if cfg.file_size_mb:
            b = cfg.file_size_mb * 1024 * 1024
            _set(resource.RLIMIT_FSIZE, (b, b))
    return _apply


def _clean_env() -> dict[str, str]:
    """Ambiente minimo: niente segreti del processo padre dentro la sandbox."""
    keep = {"PATH", "LANG", "LC_ALL", "TERM", "HOME", "TMPDIR"}
    env = {k: v for k, v in os.environ.items() if k in keep}
    env.setdefault("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    return env


def _bwrap_argv(cfg: SandboxConfig, argv: list[str]) -> list[str]:
    cmd = ["bwrap", "--die-with-parent", "--unshare-pid", "--unshare-ipc",
           "--proc", "/proc", "--dev", "/dev"]
    if cfg.read_only_root:
        for d in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc"):
            if os.path.exists(d):
                cmd += ["--ro-bind", d, d]
    else:
        cmd += ["--ro-bind", "/", "/"]
    cmd += ["--tmpfs", "/tmp"]
    if cfg.workdir:
        cmd += ["--bind", cfg.workdir, cfg.workdir, "--chdir", cfg.workdir]
    if not cfg.allow_network:
        cmd += ["--unshare-net"]
    return cmd + argv


def _firejail_argv(cfg: SandboxConfig, argv: list[str]) -> list[str]:
    cmd = ["firejail", "--quiet", "--private-tmp", "--caps.drop=all", "--nonewprivs"]
    if not cfg.allow_network:
        cmd += ["--net=none"]
    if cfg.workdir:
        cmd += [f"--private={cfg.workdir}"]
    return cmd + argv


def run_sandboxed(argv: list[str], cfg: SandboxConfig | None = None,
                  timeout: float = 300.0) -> SandboxResult:
    """Esegue `argv` (lista di argomenti, MAI shell) nella sandbox migliore.

    Restituisce sempre un SandboxResult con il campo `backend` che dice quale
    isolamento e' stato realmente applicato.
    """
    cfg = cfg or SandboxConfig()
    backend = available_backend()

    if backend == "bubblewrap":
        full = _bwrap_argv(cfg, argv)
        preexec = None
    elif backend == "firejail":
        full = _firejail_argv(cfg, argv)
        preexec = None
    else:  # rlimit o none
        full = argv
        preexec = _rlimit_preexec(cfg) if (resource is not None and os.name != "nt") else None

    try:
        proc = subprocess.run(
            full, capture_output=True, text=True, timeout=timeout,
            env=_clean_env(), preexec_fn=preexec,
            cwd=cfg.workdir if (cfg.workdir and backend in ("rlimit", "none")) else None,
        )
    except subprocess.TimeoutExpired as e:
        return SandboxResult(
            returncode=124,
            stdout=e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""),
            stderr=(e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""))
                   + f"\n[sandbox] timeout dopo {timeout:.0f}s",
            backend=backend, timed_out=True, argv=full,
        )
    return SandboxResult(
        returncode=proc.returncode, stdout=proc.stdout or "", stderr=proc.stderr or "",
        backend=backend, argv=full,
    )
