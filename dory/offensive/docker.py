"""Run the offensive tools inside the Dockerfile.offensive container.

Most laptops (Windows above all) have no bubblewrap or firejail, so there's no
local sandbox. The Docker container IS the isolation there. When the person
confirms the offensive run, DORY starts this container by itself and runs the
attack tools inside it: the person doesn't have to open Docker, build an image
or mount anything by hand.

This does NOT weaken a control. The container only ever starts AFTER the manual
confirmation, the target still has to be authorized, and if Docker isn't
installed or isn't running DORY stops with a clear message instead of attacking
on the bare host. DORY never attacks outside an isolated environment.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

IMAGE = "dory-offensive:latest"
DOCKERFILE = "Dockerfile.offensive"


@dataclass
class EngineStatus:
    ready: bool
    reason: str


def _run(argv: list[str], timeout: float, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, **kw)


def engine_ready(timeout: float = 25.0) -> EngineStatus:
    """Is Docker installed AND running? (we need both to start the container)."""
    if not shutil.which("docker"):
        return EngineStatus(False, "Docker isn't installed (install Docker Desktop).")
    try:
        r = _run(["docker", "info"], timeout=timeout)
    except Exception as e:  # noqa: BLE001 - any failure means "not usable"
        return EngineStatus(False, f"can't talk to Docker ({type(e).__name__}).")
    if r.returncode != 0:
        return EngineStatus(False, "Docker is installed but the engine isn't running "
                                   "(open Docker Desktop and wait for it to start).")
    return EngineStatus(True, "Docker engine is running.")


def image_present(image: str = IMAGE, timeout: float = 25.0) -> bool:
    try:
        return _run(["docker", "image", "inspect", image], timeout=timeout).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def build_image(context: str = ".", image: str = IMAGE, dockerfile: str = DOCKERFILE,
                timeout: float = 1800.0, log=lambda s: None) -> tuple[bool, str]:
    path = os.path.join(context, dockerfile)
    if not os.path.exists(path):
        return False, f"{dockerfile} not found in {os.path.abspath(context)}"
    log(f"  building the offensive image ({image}) - first time only, "
        "this can take a few minutes...")
    try:
        r = _run(["docker", "build", "-f", dockerfile, "-t", image, context], timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "the image build took too long and was stopped."
    except Exception as e:  # noqa: BLE001
        return False, f"docker build failed ({type(e).__name__})."
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        return False, "docker build failed: " + (tail[-1] if tail else "unknown error")
    return True, f"image {image} is ready."


def ensure_image(context: str = ".", image: str = IMAGE, log=lambda s: None) -> tuple[bool, str]:
    """Builds the offensive image if it isn't here yet. Returns (ok, message)."""
    if image_present(image):
        return True, f"image {image} is already here."
    return build_image(context=context, image=image, log=log)


def run_tool(binary: str, args: list[str], timeout: float,
             image: str = IMAGE, context: str = ".") -> subprocess.CompletedProcess:
    """Runs one offensive binary inside the container, on the confirmed target.

    The container's own entrypoint is `python`; we override it so a plain tool
    (sqlmap, hydra, commix...) runs directly. A local ./data folder, if present,
    is mounted read-only at /data for the brute-force wordlists.
    """
    cmd = ["docker", "run", "--rm", "--entrypoint", binary]
    data = os.path.abspath(os.path.join(context, "data"))
    if os.path.isdir(data):
        cmd += ["-v", f"{data}:/data:ro"]
    cmd += [image, *args]
    return _run(cmd, timeout=timeout)
