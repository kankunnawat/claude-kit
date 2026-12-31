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
  actual=$("$check" "$file" "$@" 2> "$tmp/errors")
  echo "$actual"
  [[ "$actual" == "$want" ]] || { echo "expected: $want" >&2; exit 1; }
}

expect 'A last=never due=yes' A
[[ ! -s "$tmp/errors" ]]
[[ ! -e "$file" ]]
echo "$now" > "$file"
expect 'A last=never due=yes' A
[[ ! -s "$tmp/errors" ]]
printf 'A %s\nB %s\nB %s\n' "$old" "$now" "$old" >> "$file"
printf 'Mac Studio %s\nMac Studio %s\n' "$old" "$now" >> "$file"
cp "$file" "$tmp/before"
expect "A last=$old due=yes
B last=$now due=no
C last=never due=yes
Mac Studio last=$now due=no" A B C "Mac Studio"
[[ ! -s "$tmp/errors" ]]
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
diff -u - "$tmp/errors" <<'EOF'
sweep-check: future time on line 3
sweep-check: future time on line 4
EOF

printf 'A invalid\nB %s\nA extra fields\nbroken\n' "$now" > "$file"
expect "A last=never due=yes
B last=$now due=no" A B
diff -u - "$tmp/errors" <<'EOF'
sweep-check: invalid entry on line 1
sweep-check: invalid entry on line 3
sweep-check: invalid entry on line 4
EOF
code=0
"$check" "$file" || code=$?
[[ $code == 2 ]]
echo "missing machine exit=$code"
for machine in "" "  "; do
  code=0
  "$check" "$file" A "$machine" || code=$?
  [[ $code == 2 ]]
done
