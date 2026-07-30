"""Watch a PID file and restart a command when the process disappears."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

DEFAULT_INTERVAL = 2.0


def read_pid(path: Path) -> int | None:
    """Return the first integer token in *path*, or None when unreadable."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    tokens = raw.strip().split(maxsplit=1)
    if not tokens:
        return None
    try:
        return int(tokens[0])
    except ValueError:
        return None


def pid_alive(pid: int) -> bool:
    """Return True when *pid* exists and can be signalled."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def launch_command(command: Sequence[str]) -> int | None:
    """Start *command* detached and return its pid when one is available."""
    if not command:
        return None
    process = subprocess.Popen(list(command), close_fds=True)
    return process.pid


@dataclass
class WatchState:
    """Counters and an audit trail for a single watch session."""

    restarts: int = 0
    events: list[dict] = field(default_factory=list)

    def record(self, kind: str, detail: object) -> dict:
        event = {"kind": kind, "detail": detail, "at": round(time.time(), 3)}
        self.events.append(event)
        return event


def watch(
    pidfile: str | Path,
    command: Sequence[str],
    interval: float = DEFAULT_INTERVAL,
    max_restarts: int = 0,
    once: bool = False,
    alive: Callable[[int], bool] = pid_alive,
    launch: Callable[[Sequence[str]], object] = launch_command,
    sleep: Callable[[float], None] = time.sleep,
    state: WatchState | None = None,
) -> WatchState:
    """Poll *pidfile* and relaunch *command* whenever the process is gone.

    A ``max_restarts`` of 0 means unlimited restarts. ``once`` performs a
    single check, which keeps the function usable from scripts and tests.
    """
    if interval <= 0:
        raise ValueError("interval must be positive")
    if max_restarts < 0:
        raise ValueError("max_restarts must not be negative")

    path = Path(pidfile)
    session = state or WatchState()

    while True:
        pid = read_pid(path)
        if pid is not None and alive(pid):
            session.record("alive", pid)
        else:
            if max_restarts and session.restarts >= max_restarts:
                session.record("gave_up", session.restarts)
                return session
            session.record("restart", list(command))
            launch(command)
            session.restarts += 1
        if once:
            return session
        sleep(interval)
