#!/bin/bash
# guard.sh — lint the spec pages a change touches, so an off-contract page never lands.
#   bash <this dir>/guard.sh            # staged .html files   (pre-commit hook)
#   bash <this dir>/guard.sh <ref>      # .html files changed since <ref>   (CI: origin/main)
# A page is linted when its sibling .md exists; other .html files are not spec pages. Exit 1 if any page fails.
#
# Adopt it in a repo:
#   local hook   printf 'bash ~/.claude/skills/rendering-specs-as-html/guard.sh\n' >> .git/hooks/pre-commit  (then chmod +x)
#                or the same line in the repo's hook runner (husky, lefthook). The kit must be installed on the machine.
#   CI           CI has no ~/.claude: copy lint.mjs and guard.sh into the repo (hausback: scripts/gates/, AlphaOS: scripts/),
#                fix `here` below to that directory, and run `bash scripts/gates/guard.sh origin/main` as a gate step.
#                lint.mjs has no dependencies, so the copy is the whole install; refresh it when the kit's lint.mjs changes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(git rev-parse --show-toplevel)"
if [ $# -gt 0 ]; then
  files="$(git -C "$root" diff --name-only --diff-filter=AMR "$1" -- '*.html')"
else
  files="$(git -C "$root" diff --cached --name-only --diff-filter=AMR -- '*.html')"
fi
rc=0; n=0
for f in $files; do
  [ -f "$root/${f%.html}.md" ] || continue
  n=$((n + 1))
  node "$here/lint.mjs" "$root/$f" --root "$root" || rc=1
done
if [ "$n" -eq 0 ]; then echo "guard: no spec pages in this change"; fi
exit "$rc"
