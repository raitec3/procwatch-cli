"""Watch a PID file and restart a command when the process disappears.

The watch loop keeps its side effects injectable so the restart policy can be
exercised in tests without spawning real processes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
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


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser used by the command line entry point."""
    parser = argparse.ArgumentParser(
        prog="procwatch",
        description="Restart a command when the process in a PID file vanishes.",
    )
    sub = parser.add_subparsers(dest="command_name", required=True)

    run = sub.add_parser("run", help="watch a PID file and relaunch on exit")
    run.add_argument("pidfile", help="path to the PID file to watch")
    run.add_argument(
        "--restart",
        nargs=argparse.REMAINDER,
        required=True,
        metavar="CMD",
        help="command to run after the watched process disappears",
    )
    run.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL,
        help="seconds between checks (default: %(default)s)",
    )
    run.add_argument(
        "--max-restarts",
        type=int,
        default=0,
        help="stop after this many restarts; 0 means unlimited",
    )
    run.add_argument("--once", action="store_true", help="check a single time")
    run.add_argument("--json", action="store_true", help="print events as JSON")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line interface and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error("--interval must be positive")
    if args.max_restarts < 0:
        parser.error("--max-restarts must not be negative")

    try:
        state = watch(
            args.pidfile,
            args.restart,
            interval=args.interval,
            max_restarts=args.max_restarts,
            once=args.once,
        )
    except KeyboardInterrupt:
        return 130

    if args.json:
        print(json.dumps(state.events, indent=2))
    else:
        print(f"restarts: {state.restarts}")
        for event in state.events:
            print(f"{event['kind']}: {event['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
