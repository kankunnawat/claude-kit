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
