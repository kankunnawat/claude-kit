#!/usr/bin/env bash
# Exercise the read-only check against a temporary sweep history.
set -euo pipefail
check="$(dirname "$0")/sweep-check.py"
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
file="$tmp/last-settle-sweep.txt"
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
old=2000-01-01T00:00:00Z

expect() {
  local want=$1 actual
  shift
  actual=$("$check" "$file" "$@")
  echo "$actual"
  [[ "$actual" == "$want" ]] || { echo "expected: $want" >&2; exit 1; }
}

expect 'A last=never due=yes' A
[[ ! -e "$file" ]]
echo "$now" > "$file"
expect 'A last=never due=yes' A
printf 'A %s\nB %s\nB %s\n' "$old" "$now" "$old" >> "$file"
cp "$file" "$tmp/before"
expect "A last=$old due=yes
B last=$now due=no
C last=never due=yes" A B C
cmp "$file" "$tmp/before"

code=0
"$check" "$tmp/missing/file" A || code=$?
[[ $code == 2 ]]
echo "wrong path exit=$code"

read -r under over future < <(python3 - <<'PY'
from datetime import datetime, timedelta, timezone
now = datetime.now(timezone.utc)
print(*[(now - timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for s in (1790, 1810, -3600)])
PY
)
printf 'A %s\nB %s\nC %s\nD %s\nD %s\n' \
  "$under" "$over" "$future" "$future" "$over" > "$file"
expect "A last=$under due=no
B last=$over due=yes
C last=never due=yes
D last=$over due=yes" A B C D

printf 'A invalid\nB %s\nA extra fields\nbroken\n' "$now" > "$file"
expect "A last=never due=yes
B last=$now due=no" A B 2> "$tmp/errors"
grep 'line 1' "$tmp/errors"
grep 'line 3' "$tmp/errors"
grep 'line 4' "$tmp/errors"
code=0
"$check" "$file" || code=$?
[[ $code == 2 ]]
echo "missing machine exit=$code"
