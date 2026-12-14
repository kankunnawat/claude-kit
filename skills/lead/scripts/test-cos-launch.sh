#!/usr/bin/env bash
# Self-check for cos-launch.sh, mostly its start on another machine (--on).
# Fakes the t3 CLI and ledger-log under a temp HOME; starts nothing real.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
T="$(mktemp -d)"
trap 'rm -r "$T" 2>/dev/null' EXIT

# Fake HOME: t3 prints a thread id and leaves a mark; ledger-log prints an id.
mkdir -p "$T/home/.t3/bin" "$T/home/.local/bin"
cat > "$T/home/.t3/bin/t3" << SH
#!/bin/sh
touch "$T/t3-called"
cat > /dev/null
echo '{"threadId":"t-local-1"}'
SH
printf '#!/bin/sh\necho L-1\n' > "$T/home/.local/bin/ledger-log"
chmod +x "$T/home/.t3/bin/t3" "$T/home/.local/bin/ledger-log"
export VERIFY_LANE_NIGHT="$T/night-until"

# An area repo with an origin; one commit on origin, one only local.
git init -q --bare "$T/origin.git"
git init -q "$T/repo"
git -C "$T/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m one
git -C "$T/repo" remote add origin "$T/origin.git"
git -C "$T/repo" push -q origin HEAD:refs/heads/main 2> /dev/null
git -C "$T/repo" fetch -q origin
on_origin=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m two
local_only=$(git -C "$T/repo" rev-parse HEAD)

printf '# Record\n\n## Log\n' > "$T/record.md"
printf 'Scout brief.\nEnd with the report line as your final reply, then stop.\n' > "$T/remote-brief.md"
printf 'Scout brief.\nEnd with exactly one message:\n~/.t3/bin/t3 thread send x "done"\n' > "$T/local-brief.md"
printf '%s' '{"machine":{"pressure":{"memory":"none","cpu":"none"},"cpuCount":8,"cpuUsedPercent":25,"memoryAvailableGb":6.3,"memoryTotalGb":17.2,"diskFreeGb":102.5}}' > "$T/calm.json"
printf '%s' '{"machine":{"pressure":{"memory":"elevated","cpu":"severe"},"cpuCount":8,"cpuUsedPercent":100,"memoryAvailableGb":4.1,"memoryTotalGb":17.2,"diskFreeGb":101.9}}' > "$T/busy.json"

launch() { HOME="$T/home" "$HERE/cos-launch.sh" --title scout-x --task "scout x" --record "$T/record.md" --repo "$T/repo" "$@" 2>&1; }
# c <name> <expected exit: 0 or fail> <text the output must hold> -- <launch args>
c() {
  local name="$1" want="$2" text="$3"; shift 4
  local out code
  rm -f "$T/t3-called"
  out=$(launch "$@"); code=$?
  if { [ "$want" = 0 ] && [ "$code" -eq 0 ]; } || { [ "$want" = fail ] && [ "$code" -ne 0 ]; }; then
    case "$out" in *"$text"*) echo "  ok   $name"; return ;; esac
  fi
  echo "  FAIL $name: want exit $want and \"$text\", got exit $code: $out"; fails=$((fails+1))
}

c "remote dry run reads that machine" 0 "slots=2 load=2 cores=8 swap=n/a" -- \
  --brief "$T/remote-brief.md" --bucket review --on Kans-MacBook-Pro --machine-json "$T/calm.json" --dry-run -- --max 2
c "remote busy machine refuses" fail "no room on Kans-MacBook-Pro now" -- \
  --brief "$T/remote-brief.md" --bucket review --on Kans-MacBook-Pro --machine-json "$T/busy.json" -- --max 2
c "remote brief with t3 thread send refuses" fail "cannot reach this machine" -- \
  --brief "$T/local-brief.md" --bucket review --on Kans-MacBook-Pro --machine-json "$T/calm.json"
c "remote implement without a sha refuses" fail "needs --worktree" -- \
  --brief "$T/remote-brief.md" --bucket implement --on Kans-MacBook-Pro --machine-json "$T/calm.json"
c "remote sha origin lacks refuses" fail "origin has no branch with $local_only" -- \
  --brief "$T/remote-brief.md" --bucket implement --worktree "$local_only" --on Kans-MacBook-Pro --machine-json "$T/calm.json"
c "--on alone refuses" fail "--on and --machine-json go together" -- \
  --brief "$T/remote-brief.md" --bucket review --on Kans-MacBook-Pro
c "local brief without a send refuses" fail "no report line (t3 thread send)" -- \
  --brief "$T/remote-brief.md" --bucket review

# A remote start: prints the delegate fields, opens the ledger row, logs, starts nothing.
rm -f "$T/t3-called"
out=$(launch --brief "$T/remote-brief.md" --bucket implement --worktree "$on_origin" \
  --on Kans-MacBook-Pro --machine-json "$T/calm.json" --model claude-opus-5-5 --effort xhigh -- --max 2); code=$?
fields=$(printf '%s\n' "$out" | sed -n 's/^delegate=//p')
if [ "$code" -eq 0 ] && [ ! -e "$T/t3-called" ] &&
  [ "$(printf '%s' "$fields" | jq -r '[.isolation, .target.providerInstanceId, .target.model, .target.options.effort] | join(" ")')" = "worktree claudeAgent claude-opus-5-5 xhigh" ] &&
  printf '%s\n' "$out" | grep -q '^ledger=L-1$' &&
  grep -q 'Starting "scout-x" on Kans-MacBook-Pro through delegate_task (ledger L-1) at load 2, 102 GiB free' "$T/record.md"; then
  echo "  ok   remote start prints delegate fields, opens the ledger row and logs"
else
  echo "  FAIL remote start: exit $code, t3 called: $([ -e "$T/t3-called" ] && echo yes || echo no), out: $out"; fails=$((fails+1))
fi

# A local start still runs t3 thread start and logs as before.
rm -f "$T/t3-called"
out=$(CAPACITY_READINGS="10 1.5 10 60 60" launch --brief "$T/local-brief.md" --bucket review); code=$?
if [ "$code" -eq 0 ] && [ -e "$T/t3-called" ] && printf '%s\n' "$out" | grep -q '^thread=t-local-1$' &&
  grep -q 'Started "scout-x" thread t-local-1 (ledger L-1) at load 1.5, 60 GiB free. Task: scout x' "$T/record.md"; then
  echo "  ok   local start runs t3 and logs as before"
else
  echo "  FAIL local start: exit $code, out: $out"; fails=$((fails+1))
fi

if [ "$fails" -eq 0 ]; then echo "all checks passed"; else echo "$fails failed"; exit 1; fi
