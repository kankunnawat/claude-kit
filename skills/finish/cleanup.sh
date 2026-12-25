#!/usr/bin/env bash
# Step 7 of the finish skill: removes a finished ticket's worktree, or says why not.
# Run it from inside that worktree, never after cd into the skill directory.
# LAND_PR_CLOSE_OUT=1 lets land-pr's close-out remove the worktree of an open PR.
( set -u
skip() { echo "CLEANUP SKIPPED: $*"; exit 0; }
WT=$(git rev-parse --show-toplevel) || skip "not in a git worktree"
WT=$(cd "$WT" && pwd -P)
# From a subfolder, git ls-files below would miss ignored files elsewhere in the worktree.
cd "$WT" || skip "cannot cd to $WT"
CD=$(cd "$(git rev-parse --git-common-dir)" && pwd -P)
MAIN=$(git -C "$CD" worktree list --porcelain | sed -n '1s/^worktree //p')
[ "$WT" != "$MAIN" ] || skip "$WT is the main checkout, not a ticket worktree"
B=$(git rev-parse --abbrev-ref HEAD); NAME=$(basename "$WT"); H=$(git rev-parse HEAD)
[ "$B" != HEAD ] || skip "detached HEAD"
# 1. In a PR and pushed. An open PR keeps its worktree until /land-pr's close-out.
P=$(gh pr view "$B" --json url,state,headRefOid -q '[.url,.state,.headRefOid]|join(" ")' 2>/dev/null) || P=
PR=${P%% *}; P=${P#* }; STATE=${P%% *}; OID=${P#* }
pushed() { R=$(git ls-remote origin "refs/heads/$B" | cut -f1)
  [ "$R" = "$H" ] || skip "origin/$B (${R:-missing}) != HEAD ($H); push first"; }
case "$STATE" in
  (OPEN) [ "${LAND_PR_CLOSE_OUT:-}" = 1 ] || skip "PR is open; the worktree stays until /land-pr ends or the PR is merged or closed"
    pushed ;;
  (MERGED|CLOSED) [ "$OID" = "$H" ] || skip "PR ended at ${OID:-missing}, not at HEAD ($H)" ;;
  ("") pushed; skip "no PR for $B" ;;
  (*) skip "PR state $STATE is not open, merged or closed" ;;
esac
# 2. Gitignored files that exist nowhere else (.env, local config). A rebuildable cache folder that is ignored as a whole is fine.
REGEN='(^|/)(node_modules|\.build|build|DerivedData|SourcePackages|Pods|dist|\.next|\.turbo|\.swiftpm|__pycache__|\.venv|target|coverage)/"?$|(^|/)\.DS_Store$'
UNIQUE=$(git ls-files --others --ignored --exclude-standard --directory | grep -Ev "$REGEN" | while IFS= read -r f; do
  f=${f%/}; if [ -d "$WT/$f" ]; then diff -rq "$WT/$f" "$MAIN/$f" >/dev/null 2>&1 || echo "$f/"
  else cmp -s "$WT/$f" "$MAIN/$f" || echo "$f"; fi; done)
[ -z "$UNIQUE" ] || skip "ignored files exist only here (copy them out first): $(echo $UNIQUE)"
# 3. Uncommitted work: back up to wip/backup-<name> with a temp index, verify on origin.
if [ -n "$(git -c status.showUntrackedFiles=normal status --porcelain)" ]; then
  T=; TMP=$(mktemp); cp "$(git rev-parse --git-path index)" "$TMP"
  GIT_INDEX_FILE=$TMP git add -A && T=$(GIT_INDEX_FILE=$TMP git write-tree); rm -f "$TMP"
  D=$(git log -1 --format=%cI HEAD)
  C=$(GIT_AUTHOR_DATE=$D GIT_COMMITTER_DATE=$D git commit-tree "$T" -p "$H" -m "wip backup of $NAME ($B)")
  [ -n "$C" ] || skip "backup commit failed"
  git push -q origin "${C}:refs/heads/wip/backup-${NAME}" || skip "backup push failed"
  [ "$(git ls-remote origin "refs/heads/wip/backup-$NAME" | cut -f1)" = "$C" ] || skip "backup verify failed"
  echo "backed up uncommitted work to wip/backup-$NAME ($C)"
  skip "worktree has uncommitted changes; backed up, but git worktree remove refuses dirty trees and --force is never used. Commit or drop them, then re-run"
fi
# 4. No live process (herdr, t3, codex, cc, editors) holds files or cwd inside it. Own session ancestry excluded.
cd "$CD" || skip "cannot cd to $CD"
ME=" $$ "; p=$$; while [ "$p" -gt 1 ]; do p=$(ps -o ppid= -p "$p" | tr -d ' '); ME="$ME$p "; done
USERS=$(lsof -nP -Fpcn 2>/dev/null | awk -v w="$WT" '/^p/{pid=substr($0,2)} /^c/{cmd=substr($0,2)} /^n/{n=substr($0,2); if (n==w || index(n, w"/")==1) print pid" "cmd}' | sort -u | while read -r pid cmd; do case "$ME" in (*" $pid "*) ;; (*) echo "${pid}:${cmd}";; esac; done)
[ -z "$USERS" ] || skip "in use by: $(echo $USERS)"
# 5. Remove from the common dir, prune, keep the branch.
KB=$(du -sk "$WT" | cut -f1)
git -c status.showUntrackedFiles=normal worktree remove "$WT" || skip "git worktree remove refused"
git worktree prune
echo "removed $WT (branch $B kept, PR $PR), freed ~$((KB/1024)) MB"
)
