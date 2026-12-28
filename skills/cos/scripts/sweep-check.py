#!/usr/bin/env python3
"""Report each Mac's last completed sweep. Never update the time file."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if len(sys.argv) < 3 or not sys.argv[1]:
    print("usage: sweep-check.py <time-file> <machine> ...", file=sys.stderr)
    sys.exit(2)

path = Path(sys.argv[1])
last = {}
try:
    if not path.parent.is_dir():
        raise FileNotFoundError(f"folder not found: {path.parent}")
    lines = path.read_text().splitlines() if path.exists() else []
    for line in lines:
        fields = line.split()
        if len(fields) < 2:  # Legacy timestamps have no machine.
            continue
        machine, stamp = fields
        when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        last[machine] = max(when, last.get(machine, when))
except (OSError, ValueError) as error:
    print(f"sweep-check: {error}", file=sys.stderr)
    sys.exit(2)

cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
for machine in sys.argv[2:]:
    when = last.get(machine)
    stamp = when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else "never"
    due = "yes" if when is None or when <= cutoff else "no"
    print(f"{machine} last={stamp} due={due}")
