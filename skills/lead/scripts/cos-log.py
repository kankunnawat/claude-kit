#!/usr/bin/env python3
"""Append one timed Log line to a record or an area file, or rotate old lines.

Usage: cos-log.py <record.md> <text-file>
       cos-log.py --rotate <record.md> [days]
The text file holds the line without a time. Newlines collapse to spaces.
The script adds the line at the end of Log, before the next level-two heading.
If Log is last or missing, it appends the line to the end of the file.
When a file `.cos-log-banned` sits beside the record, each of its non-empty
lines that does not start with "#" is a regular expression, matched without
case; a line that matches one is refused (exit 3) and nothing is written.
--rotate requires a "## Log" heading.
It moves Log lines older than <days> (default 7) to
<record-stem>.log-<YYYY-MM>.md beside the record, by each line's own month,
appending, and prints each archive path. It reads only the Log section, up to
the next "## " heading. Unstamped lines directly under a moved line (up to a
blank line) move with it. It writes each archive through a temp file, skips
an entry the archive already holds, and checks the archive before it rewrites
the record, so a rerun after a failed run adds no duplicate. It changes
nothing when no line is old. COS_LOG_TODAY=YYYY-MM-DD sets today (for the
test).
"""
import os
import re
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

STAMP = re.compile(r"^- (\d{4}-\d{2}-\d{2}) \d{2}:\d{2}Z ")


def log_bounds(lines):
    heading = next((i for i, line in enumerate(lines) if line.rstrip() == "## Log"), None)
    if heading is None:
        return None, len(lines)
    end = next((i for i in range(heading + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return heading, end


def append_line(record: Path, line: str) -> None:
    with record.open(newline="") as handle:
        lines = handle.readlines()
    heading, end = log_bounds(lines)
    if heading is None or end == len(lines):
        if lines and not lines[-1].endswith(("\n", "\r")):
            line = "\n" + line
        with record.open("a") as handle:
            handle.write(line)
        return

    # Keep the blank separator with the following section.
    while end > heading + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, line)
    record = record.resolve()
    with tempfile.TemporaryDirectory(dir=record.parent) as scratch:
        temp = Path(scratch) / record.name
        temp.write_text("".join(lines))
        shutil.copymode(record, temp)
        os.replace(temp, record)


def rotate(record: Path, days: int) -> int:
    today = date.fromisoformat(os.environ.get("COS_LOG_TODAY") or datetime.now(timezone.utc).date().isoformat())
    cutoff = (today - timedelta(days=days)).isoformat()
    lines = record.read_text().splitlines(keepends=True)
    heading, end = log_bounds(lines)
    if heading is None:
        print(f"no Log heading in {record}", file=sys.stderr)
        return 2
    keep, moved, entry = lines[: heading + 1], {}, None
    for line in lines[heading + 1 : end]:
        match = STAMP.match(line)
        if match and match.group(1) < cutoff:
            entry = []
            moved.setdefault(match.group(1)[:7], []).append(entry)
        elif match or not line.strip():
            entry = None
        if entry is None:
            keep.append(line)
        else:
            entry.append(line if line.endswith("\n") else line + "\n")
    keep += lines[end:]
    if not moved:
        print("rotated=0")
        return 0
    for month, entries in sorted(moved.items()):
        archive = record.with_name(f"{record.stem}.log-{month}.md")
        try:
            held = archive.read_text() if archive.exists() else ""
            if held and not held.endswith("\n"):
                held += "\n"
            texts = ["".join(e) for e in entries]
            new = [t for t in texts if "\n" + t not in "\n" + held]
            temp = archive.with_name(archive.name + ".rotating")
            temp.write_text(held + "".join(new))
            os.replace(temp, archive)
            written = "\n" + archive.read_text()
        except OSError as error:
            print(f"archive write failed, record unchanged: {archive}: {error}", file=sys.stderr)
            return 1
        if any("\n" + t not in written for t in texts):
            print(f"archive check failed, record unchanged: {archive}", file=sys.stderr)
            return 1
        print(f"archive={archive}")
    temp = record.with_name(record.name + ".rotating")
    temp.write_text("".join(keep))
    os.replace(temp, record)
    print(f"rotated={sum(len(e) for es in moved.values() for e in es)}")
    return 0


def main() -> int:
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--rotate":
        record = Path(sys.argv[2])
        days = sys.argv[3] if len(sys.argv) == 4 else "7"
        if not record.is_file() or not days.isdigit():
            print("usage: cos-log.py --rotate <record.md> [days]", file=sys.stderr)
            return 2
        return rotate(record, int(days))
    if len(sys.argv) != 3:
        print("usage: cos-log.py <record.md> <text-file>", file=sys.stderr)
        return 2
    record, source = Path(sys.argv[1]), Path(sys.argv[2])
    if not record.is_file():
        print(f"record not found: {record}", file=sys.stderr)
        return 2
    text = " ".join(source.read_text().split())
    if text.startswith("- "):
        text = text[2:]
    if not text:
        print("empty log line", file=sys.stderr)
        return 2
    banned = record.with_name(".cos-log-banned")
    if banned.is_file():
        patterns = [p for p in banned.read_text().splitlines() if p.strip() and not p.startswith("#")]
        hits = [p for p in patterns if re.search(p, text, re.IGNORECASE)]
        if hits:
            print(f"banned pattern in log line, nothing written: {', '.join(hits)}", file=sys.stderr)
            return 3
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%MZ")
    append_line(record, f"- {stamp} {text}\n")
    print(stamp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
