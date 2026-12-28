"""The sandbox engine: picks the backend and launches the command."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

try:  # the resource module only exists on Unix (Linux/Mac)
    import resource
except ImportError:  # pragma: no cover - Windows
    resource = None  # type: ignore


@dataclass
class SandboxConfig:
    """How to constrain a command."""

    allow_network: bool = True        # network tools need it
    cpu_seconds: int = 300            # max CPU time
    memory_mb: int = 1024            # max memory (RLIMIT_AS)
    max_processes: int = 64          # how many processes/threads it may create
    file_size_mb: int = 256          # max size of files written
    read_only_root: bool = True      # (bwrap only) system filesystem read-only
    workdir: str | None = None       # writable working directory


@dataclass
class SandboxResult:
    """Outcome of a sandboxed run."""

    returncode: int
    stdout: str
    stderr: str
    backend: str                      # which isolation was actually used
    timed_out: bool = False
    argv: list[str] = field(default_factory=list)


@lru_cache(maxsize=None)
def _bwrap_works(path: str) -> bool:
    """Installed isn't enough: inside a default Docker container bwrap is there
    but isn't allowed to create namespaces, and every command would fail."""
    try:
        return subprocess.run(_bwrap_argv(SandboxConfig(), ["true"]),
                              capture_output=True, timeout=10,
                              env=_clean_env()).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def available_backend() -> str:
    """The best backend that really works on this machine."""
    bwrap = shutil.which("bwrap")
    if bwrap and _bwrap_works(bwrap):
        return "bubblewrap"
    if shutil.which("firejail"):
        return "firejail"
    if resource is not None:
        return "rlimit"
    return "none"


def describe_backend(backend: str | None = None) -> str:
    """One-line explanation of the isolation level."""
    backend = backend or available_backend()
    return {
        "bubblewrap": "namespaces: read-only filesystem, network can be disabled (strong isolation)",
        "firejail": "profile-based sandbox, network can be disabled (medium isolation)",
        "rlimit": "caps on CPU/memory/processes/files, no network isolation (fallback)",
        "none": "no sandbox available: direct execution",
    }.get(backend, backend)


def _rlimit_preexec(cfg: SandboxConfig):
    """Runs in the child BEFORE the command: applies the limits (Unix)."""
    def _apply() -> None:
        os.setsid()  # separate session: a kill does not reach the parent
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
                pass  # some platforms do not allow it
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
    """Minimal environment: none of the parent process's secrets inside the sandbox."""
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
    """Runs `argv` (a list of arguments, NEVER a shell) in the best sandbox.

    Always returns a SandboxResult whose `backend` field says which isolation
    was actually applied.
    """
    cfg = cfg or SandboxConfig()
    backend = available_backend()

    if backend == "bubblewrap":
        full = _bwrap_argv(cfg, argv)
        preexec = None
    elif backend == "firejail":
        full = _firejail_argv(cfg, argv)
        preexec = None
    else:  # rlimit or none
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
                   + f"\n[sandbox] timed out after {timeout:.0f}s",
            backend=backend, timed_out=True, argv=full,
        )
    return SandboxResult(
        returncode=proc.returncode, stdout=proc.stdout or "", stderr=proc.stderr or "",
        backend=backend, argv=full,
    )
