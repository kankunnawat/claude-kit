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
echo "\$*" > "$T/start-args"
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
git -C "$T/origin.git" symbolic-ref HEAD refs/heads/main
git -C "$T/repo" remote set-head origin --auto > /dev/null
on_origin=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m two
local_only=$(git -C "$T/repo" rev-parse HEAD)

printf '# Record\n\n## Log\n' > "$T/record.md"
printf 'Scout brief.\nEnd with the report line as your final reply, then stop.\n' > "$T/remote-brief.md"
printf 'Scout brief.\nEnd with exactly one message:\n~/.t3/bin/t3 thread send x "done"\n' > "$T/local-brief.md"
printf 'Review a change that drops t3 thread send from a brief.\nEnd with the report line as your final reply, then stop.\n' > "$T/mention-brief.md"
printf 'Scout brief.\nWhen done, send one message:\n~/.t3/bin/t3 thread send abc "done"\nYour final reply is short.\n' > "$T/reworded-brief.md"
printf 'Scout brief.\nUse t3 thread send example "done" and keep your final reply short.\n' > "$T/short-send-brief.md"
printf 'Scout brief.\nPut the report in your final reply.\n' > "$T/loose-brief.md"
: > "$T/empty-brief.md"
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

# Remote briefs that name a sha, as the skill asks.
for sha in "$on_origin" "$local_only"; do
  printf 'Worker brief. Cut from %s.\nEnd with the report line as your final reply, then stop.\n' "$sha" > "$T/brief-$sha.md"
done

c "remote dry run reads that machine" 0 "slots=2 load=2 cores=8 swap=n/a" -- \
  --brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json" --dry-run -- --max 2
c "remote busy machine refuses" fail "no room on Studio-Pro now" -- \
  --brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/busy.json" -- --max 2
c "remote brief that mentions t3 thread send is accepted" 0 "dry run: nothing started" -- \
  --brief "$T/mention-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json" --dry-run
c "--started with --dry-run refuses" fail "does not go with --dry-run" -- \
  --brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json" --started mcp:x --dry-run
c "remote brief with a reworded send line refuses" fail "cannot reach this machine" -- \
  --brief "$T/reworded-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json"
c "remote brief with t3 thread send refuses" fail "cannot reach this machine" -- \
  --brief "$T/local-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json"
c "remote brief with a short send command refuses" fail "cannot reach this machine" -- \
  --brief "$T/short-send-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json"
c "remote brief without the exact report line refuses" fail "lacks the report line" -- \
  --brief "$T/loose-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json"
c "local start with a reading after -- refuses" fail "goes before --" -- \
  --brief "$T/local-brief.md" --bucket review -- --machine-json "$T/calm.json"
c "remote start with a second reading after -- refuses" fail "goes before --" -- \
  --brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/busy.json" -- --machine-json "$T/calm.json"
c "remote implement without a sha refuses" fail "needs --worktree" -- \
  --brief "$T/remote-brief.md" --bucket implement --on Studio-Pro --machine-json "$T/calm.json"
c "remote brief that does not name the sha refuses" fail "does not name $on_origin" -- \
  --brief "$T/remote-brief.md" --bucket implement --worktree "$on_origin" --on Studio-Pro --machine-json "$T/calm.json"
c "remote sha origin lacks refuses" fail "origin has no branch with $local_only" -- \
  --brief "$T/brief-$local_only.md" --bucket implement --worktree "$local_only" --on Studio-Pro --machine-json "$T/calm.json"
# A branch deleted on origin still shows here until a fetch prunes it.
git -C "$T/repo" push -q origin "$local_only:refs/heads/temp" 2> /dev/null
git -C "$T/repo" fetch -q origin
git -C "$T/origin.git" branch -q -D temp
c "remote sha on a branch origin deleted refuses" fail "origin has no branch with $local_only" -- \
  --brief "$T/brief-$local_only.md" --bucket implement --worktree "$local_only" --on Studio-Pro --machine-json "$T/calm.json"
c "remote claudeWork refuses" fail "claudeWork sessions stay on this machine" -- \
  --brief "$T/remote-brief.md" --bucket review --provider claudeWork --on Studio-Pro --machine-json "$T/calm.json"
c "--on alone refuses" fail "--on and --machine-json go together" -- \
  --brief "$T/remote-brief.md" --bucket review --on Studio-Pro
c "--started alone refuses" fail "--started needs both" -- \
  --brief "$T/remote-brief.md" --bucket review --started mcp:x
c "local brief without a send refuses" fail "no report line (t3 thread send)" -- \
  --brief "$T/remote-brief.md" --bucket review

# A remote start, first run: prints the launch fields; no thread, ledger row or log line.
rm -f "$T/t3-called"
before=$(cat "$T/record.md")
out=$(launch --brief "$T/brief-$on_origin.md" --bucket implement --worktree "$on_origin" \
  --on Studio-Pro --machine-json "$T/calm.json" --model claude-opus-5-6 --effort xhigh -- --max 2); code=$?
fields=$(printf '%s\n' "$out" | sed -n 's/^launch=//p')
if [ "$code" -eq 0 ] && [ ! -e "$T/t3-called" ] && [ "$(cat "$T/record.md")" = "$before" ] &&
  ! printf '%s\n' "$out" | grep -q '^ledger=' &&
  [ "$(printf '%s' "$fields" | jq -r '[.workspaceStrategy.type, .workspaceStrategy.baseRef, .workspaceStrategy.startFromOrigin, .modelSelection.instanceId, .modelSelection.model, .modelSelection.options.effort, .notifyOnCompletion] | join(" ")')" = "worktree $on_origin true claudeAgent claude-opus-5-6 xhigh true" ] &&
  printf '%s' "$fields" | jq -e '.clientRequestId | startswith("cos-scout-x-")' > /dev/null &&
  [ "$(printf '%s' "$fields" | jq -j .message)" = "$(cat "$T/brief-$on_origin.md")" ]; then
  echo "  ok   remote first run prints launch fields and records nothing"
else
  echo "  FAIL remote first run: exit $code, t3 called: $([ -e "$T/t3-called" ] && echo yes || echo no), out: $out"; fails=$((fails+1))
fi

# A remote review with no sha starts from origin's default branch.
out=$(launch --brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json"); code=$?
if [ "$code" -eq 0 ] && [ "$(printf '%s\n' "$out" | sed -n 's/^launch=//p' | jq -r .workspaceStrategy.baseRef)" = origin/main ]; then
  echo "  ok   remote review with no sha starts from origin/main"
else
  echo "  FAIL remote review with no sha: exit $code, out: $out"; fails=$((fails+1))
fi

# Second run with --started: opens the ledger row and logs, even on a busy reading
# and with a sha that origin no longer shows.
rm -f "$T/t3-called"
out=$(launch --brief "$T/brief-$on_origin.md" --bucket implement --worktree "$local_only" \
  --on Studio-Pro --machine-json "$T/busy.json" --started mcp:launch:abc --model claude-opus-5-6 --effort xhigh); code=$?
if [ "$code" -eq 0 ] && [ ! -e "$T/t3-called" ] && printf '%s\n' "$out" | grep -q '^ledger=L-1$' &&
  grep -q 'Started "scout-x" on Studio-Pro thread mcp:launch:abc (ledger L-1). Task: scout x$' "$T/record.md"; then
  echo "  ok   remote --started opens the ledger row and logs the thread"
else
  echo "  FAIL remote --started: exit $code, out: $out, record: $(tail -n 1 "$T/record.md")"; fails=$((fails+1))
fi

# --started records a running session even when its brief was emptied since.
out=$(launch --brief "$T/empty-brief.md" --bucket review --on Studio-Pro \
  --machine-json "$T/calm.json" --started mcp:launch:def); code=$?
if [ "$code" -eq 0 ] && grep -q 'Started "scout-x" on Studio-Pro thread mcp:launch:def (ledger L-1). Task: scout x$' "$T/record.md"; then
  echo "  ok   remote --started records with an empty brief"
else
  echo "  FAIL remote --started with an empty brief: exit $code, out: $out"; fails=$((fails+1))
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

# Without --effort, a Claude review and a Claude lane both get medium.
fields=$(launch --brief "$T/remote-brief.md" --bucket review --on Studio-Pro \
  --machine-json "$T/calm.json" | sed -n 's/^launch=//p' | jq -r '.modelSelection | .model + " " + .options.effort')
if [ "$fields" = "claude-opus-5-6 medium" ]; then echo "  ok   review defaults to medium"; else
  echo "  FAIL review default effort: $fields"; fails=$((fails+1)); fi
fields=$(launch --brief "$T/brief-$on_origin.md" --bucket implement --worktree "$on_origin" --on Studio-Pro \
  --machine-json "$T/calm.json" | sed -n 's/^launch=//p' | jq -r '.modelSelection | .model + " " + .options.effort')
if [ "$fields" = "claude-opus-5-6 medium" ]; then echo "  ok   implement defaults to medium"; else
  echo "  FAIL implement default effort: $fields"; fails=$((fails+1)); fi
# Claude models on Antigravity stop at high, so the default follows the provider.
for bucket in review implement; do
  c "Antigravity Claude $bucket defaults to high" 0 '"thought_level":"high"' -- \
    --brief "$T/brief-$on_origin.md" --bucket "$bucket" --worktree "$on_origin" --on Studio-Pro \
    --machine-json "$T/calm.json" --provider antigravity_2 --model claude-opus-5-5
done

# Only the launch machine knows its provider IDs and quota.
cat > "$T/home/.local/bin/agy-route" <<'SH'
#!/bin/sh
[ "$1" = --provider-id ] && [ -n "$ROUTE" ] || exit 1
echo "$ROUTE"
SH
chmod +x "$T/home/.local/bin/agy-route"
export CAPACITY_READINGS="10 1.5 10 60 60"
gemini=(--brief "$T/local-brief.md" --bucket review --model gemini-test)
for id in antigravity_2 antigravity_antigravity_2 antigravity_agy2 antigravity; do
  if ROUTE="$id" launch "${gemini[@]}" >/dev/null &&
    grep -qF -- "--provider $id --model gemini-test --option thought_level=high" "$T/start-args"; then
    echo "  ok   local Gemini uses $id"
  else
    echo "  FAIL local Gemini route $id"; fails=$((fails+1))
  fi
done
export ROUTE=""
c "empty provider refuses" fail "empty provider" -- "${gemini[@]}" --provider ""
c "quota lookup failure stops launch" fail "Gemini account check failed" -- "${gemini[@]}"
ROUTE=claudeAgent c "unrecognized route refuses" fail "unexpected Gemini provider" -- "${gemini[@]}"
c "Gemini dry run skips quota lookup" 0 "dry run: nothing started" -- "${gemini[@]}" --dry-run
c "explicit account skips quota lookup" 0 "thread=t-local-1" -- "${gemini[@]}" --provider antigravity
remote=(--brief "$T/remote-brief.md" --bucket review --on Studio-Pro --machine-json "$T/calm.json" --model gemini-test)
c "remote Gemini needs the target provider" fail "pass --provider" -- "${remote[@]}"
c "remote Gemini keeps the target provider" 0 '"instanceId":"antigravity_antigravity_2"' -- \
  "${remote[@]}" --provider antigravity_antigravity_2
c "remote Gemini keeps antigravity_agy2" 0 '"instanceId":"antigravity_agy2"' -- \
  "${remote[@]}" --provider antigravity_agy2

if [ "$fails" -eq 0 ]; then echo "all checks passed"; else echo "$fails failed"; exit 1; fi
