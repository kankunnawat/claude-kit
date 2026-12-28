#!/usr/bin/env python3
"""Report each Mac's last completed sweep. Never update the time file."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if len(sys.argv) < 3 or not sys.argv[1] or any(not name.strip() for name in sys.argv[2:]):
    print("usage: sweep-check.py <time-file> <machine> ...", file=sys.stderr)
    sys.exit(2)

path = Path(sys.argv[1])
now = datetime.now(timezone.utc)
last = {}
try:
    if not path.parent.is_dir():
        raise FileNotFoundError(f"folder not found: {path.parent}")
    lines = path.read_text().splitlines() if path.exists() else []
    for number, line in enumerate(lines, 1):
        fields = line.strip().rsplit(None, 1)
        if not fields:
            continue
        try:
            if len(fields) == 1:  # Legacy timestamps have no machine.
                datetime.fromisoformat(line.strip().replace("Z", "+00:00"))
                continue
            machine, stamp = fields
            when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            print(f"sweep-check: invalid entry on line {number}", file=sys.stderr)
            continue
        if when > now:
            print(f"sweep-check: future time on line {number}", file=sys.stderr)
            continue
        last[machine] = max(when, last.get(machine, when))
except (OSError, ValueError) as error:
    print(f"sweep-check: {error}", file=sys.stderr)
    sys.exit(2)

cutoff = now - timedelta(minutes=30)
for machine in sys.argv[2:]:
    when = last.get(machine)
    stamp = when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else "never"
    due = "yes" if when is None or when <= cutoff else "no"
    print(f"{machine} last={stamp} due={due}")
