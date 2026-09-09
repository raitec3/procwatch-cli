# procwatch-cli

`procwatch` keeps an eye on a PID file. When the process named in that file
disappears, it runs your restart command so the service comes back on its own.

The whole tool is one standard-library module plus unittest tests, so you can
read it in a sitting and adapt it to your own supervisor.

## What it does

- reads the first integer in the PID file and ignores any trailing columns
- treats a missing file, an empty file, or garbage text as "process is gone"
- probes the process with `os.kill(pid, 0)` and counts permission errors as alive
- runs the restart command and increments a counter for each attempt
- stops after `--max-restarts` when a limit is set, otherwise watches forever

## Usage

```
python -m procwatch run app.pid --restart run/app --interval 5
```

A single check with the event log printed as JSON:

```
python -m procwatch run app.pid --once --json --restart run/app
```

```
[
  {
    "kind": "alive",
    "detail": 4242,
    "at": 1710000000.123
  }
]
```

## Edge cases worth knowing

- the PID file is re-read on every poll, so log rotation is safe
- a recycled PID can look alive even after your service has died
- `--restart` takes the rest of the command line, so put other flags first
- `--interval` must be positive and `--max-restarts` cannot be negative

## Tests

```
python -m unittest discover -s tests -v
```

The watch loop accepts `alive`, `launch`, and `sleep` callables, which lets the
tests drive it without spawning real processes.
