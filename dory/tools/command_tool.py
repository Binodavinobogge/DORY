"""Universal adapter for external tools (nmap, whatweb, ...).

SAFETY: we run commands as a LIST of arguments (shell=False) -> no injection.
The LLM brain does NOT write free-form commands: it can only pick a "profile"
from the ones we define (e.g. nmap: fast/full/service). Any other param is
ignored.

Arguments can hold these placeholders, filled in from the target:
    {target}    as typed            {url}       http(s)://host[:port][/path]
    {host}      host or IP only     {hostport}  host:port (443 by default)
    {domain}    host without www.   {ip}        numeric address (resolved)

A tool can never hang a run: it gets no keyboard input, and when the time is
up (or the run is interrupted) it is killed with everything it started.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
from typing import Any

from .base import Tool, ToolResult
from .target import SCHEMES, Target, parse_target


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kills the command and its children (rustscan starts nmap, and so on)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


class CommandTool(Tool):
    def __init__(self, name: str, binary: str, args: list[str], description: str,
                 profiles: dict[str, list[str]] | None = None,
                 placeholder: str = "{target}", timeout: float = 120.0,
                 aliases: tuple[str, ...] = (), stdin: str | None = None,
                 files: tuple[str, ...] = (), strict: bool = False):
        self.name = name
        self.binary = binary
        self.args = args                      # default arguments
        self.description = description
        self.profiles = profiles or {}        # allowed profiles: name -> arguments
        self.placeholder = placeholder
        self.timeout = timeout
        self.aliases = aliases                # other names the command goes by
        self.stdin = stdin                    # text to feed it (same placeholders)
        self.files = files                    # files it needs (e.g. a wordlist)
        self.strict = strict                  # exit code != 0 is always a failure
        self._running: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------- params
    def _uses_url(self) -> bool:
        every = [self.args, *self.profiles.values()]
        return any("{url}" in a for args in every for a in args)

    def param_help(self) -> dict[str, str]:
        out = {}
        if self.profiles:
            out["profile"] = "one of: " + ", ".join(self.profiles)
        if self._uses_url():
            out["scheme"] = "http or https, when the target has none (default https)"
        return out

    def param_choices(self) -> dict[str, list[str]]:
        out = {}
        if self.profiles:
            out["profile"] = list(self.profiles)
        if self._uses_url():
            out["scheme"] = list(SCHEMES)
        return out

    def _chosen_args(self, params: dict[str, Any]) -> list[str]:
        profile = params.get("profile")
        return self.profiles.get(profile, self.args) if self.profiles else self.args

    # ------------------------------------------------------- availability
    def _path(self) -> str | None:
        return next((p for b in (self.binary, *self.aliases) if (p := shutil.which(b))), None)

    def missing(self) -> str | None:
        if not self._path():
            return f"'{self.binary}' is not installed or not on PATH"
        gone = [f for f in self.files if not os.path.exists(f)]
        return f"{self.name}: missing file {gone[0]}" if gone else None

    # ------------------------------------------------------------ command
    def _values(self, target: str, params: dict[str, Any]) -> dict[str, str]:
        t: Target = parse_target(target)
        return {self.placeholder: target, "{host}": t.host, "{domain}": t.domain,
                "{url}": t.url(params.get("scheme")), "{hostport}": t.hostport()}

    @staticmethod
    def _fill(text: str, values: dict[str, str]) -> str:
        for key, value in values.items():
            text = text.replace(key, value)
        return text

    def describe_command(self, target: str, **params: Any) -> str:
        try:
            values = self._values(target, params)
        except ValueError:
            values = {self.placeholder: target}
        return " ".join([self.binary] + [self._fill(a, values)
                                         for a in self._chosen_args(params)])

    def interrupt(self) -> None:
        with self._lock:
            running = list(self._running)
        for proc in running:
            _kill_tree(proc)

    def run(self, target: str, **params: Any) -> ToolResult:
        problem = self.missing()
        if problem:
            return ToolResult(status="error", summary=problem, error=problem)

        # pick the arguments: a valid profile, otherwise the defaults
        profile = params.get("profile")
        chosen = self._chosen_args(params)
        try:
            values = self._values(target, params)
            if any("{ip}" in a for a in chosen):
                values["{ip}"] = parse_target(target).resolve()
        except (ValueError, OSError) as e:
            return ToolResult(status="error", summary=f"{self.name}: cannot use target {target}",
                              error=f"{type(e).__name__}: {e}")
        argv = [self._path()] + [self._fill(a, values) for a in chosen]
        feed = self._fill(self.stdin, values) if self.stdin is not None else None

        try:
            proc = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                stdin=subprocess.PIPE if feed is not None else subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace",
                start_new_session=os.name != "nt")
        except Exception as e:
            return ToolResult(status="error", summary=f"{self.name}: execution error",
                              error=f"{type(e).__name__}: {e}")
        with self._lock:
            self._running.add(proc)
        timed_out = False
        try:
            try:
                stdout, stderr = proc.communicate(feed, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_tree(proc)
                try:  # keep what it printed before the time ran out
                    stdout, stderr = proc.communicate(timeout=5)
                except (subprocess.TimeoutExpired, ValueError):
                    stdout, stderr = "", ""
        except BaseException:  # Ctrl+C: leave nothing running behind
            _kill_tree(proc)
            raise
        finally:
            with self._lock:
                self._running.discard(proc)

        data = {"command": argv, "returncode": proc.returncode,
                "stdout": stdout, "stderr": stderr}
        if timed_out:
            return ToolResult(status="error", data=data, error="timeout",
                              summary=f"{self.name}: timed out after {self.timeout:.0f}s")

        output = (stdout.strip() or stderr.strip())
        first = output.splitlines()[0].strip() if output else "(no output)"
        used = profile if profile in self.profiles else "default"
        # some scanners exit != 0 just because they found something: for those
        # it only counts as a failure when there is no result at all
        failed = proc.returncode != 0 and (self.strict or not stdout.strip())
        return ToolResult(
            status="error" if failed else "ok",
            summary=f"{self.name} [{used}] on {target} (exit {proc.returncode}) - {first[:160]}",
            data=data,
            error=f"exit code {proc.returncode}" if failed else None,
        )
