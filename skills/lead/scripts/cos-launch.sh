#!/usr/bin/env bash
# Start one session for a lead: machine budget, thread, ledger row, log line.
# Usage:
#   cos-launch.sh --title T --brief FILE --bucket implement|review \
#     --task TEXT --record RECORD.md \
#     --repo DIR [--worktree FULL_SHA] [--provider P] [--model ID] \
#     [--effort E] [--on MACHINE --machine-json FILE [--started ID]] \
#     [--dry-run] [-- CAPACITY_FLAGS...]
# The machine budget comes from capacity.sh next to this file; a start is
# refused when it prints slots=0. Flags after -- go to capacity.sh (the
# machine's numbers from the roster, --quiet-hours).
# Every start names its provider, model and effort (default claudeAgent,
# claude-opus-5-6; effort xhigh for review and medium for implement on
# claudeAgent and claudeWork, high on every other provider), so no session
# runs on a project default.
# --repo is required: the area checkout, or a lane's own worktree. The thread
# starts in that folder's t3 project, never in the folder the script ran from.
# An implement lane needs --worktree (new lane) or --repo set to the lane's
# existing worktree (a fix round), so it never starts in the shared checkout.
# Exits non-zero if a check or the start fails. A start that returns no
# thread id may still have left a thread: check `t3 thread list`.
# Once the thread runs, a ledger or log failure only warns; thread= is always printed.
# --on MACHINE (the roster's machine name) sends the session to another linked
# machine. The t3 CLI starts threads on this machine only, so the script
# starts nothing there. First run: it checks, reads the budget from FILE
# (what t3_environment_read returns for that machine) through
# capacity.sh --machine-json with that machine's roster flags after --, and
# prints launch= with the t3_thread_launch fields. The lead starts the session
# with t3_thread_launch (delegate_task cannot give a session on a linked
# machine its own worktree), then runs the same command again with --started
# and the thread id it returned: that run opens the ledger row and writes the
# log line, and reads no budget or brief. Such a session always gets a new worktree
# there, from the --worktree sha or origin's default branch; an implement
# start needs --worktree with a sha that origin already has and that the
# brief names; the brief ends with the report as its final reply, because
# t3 thread send cannot reach this machine; and claudeWork stays on this
# machine.
set -euo pipefail

title="" brief="" bucket="" task="" record="" worktree="" repo="" repo_set=0 model_set=0
on="" machine_json="" started=""
model="claude-opus-5-6" provider="" effort="" dry=0
capacity_flags=()
while [ $# -gt 0 ]; do
  case "$1" in
    --title) title="$2"; shift 2 ;;
    --brief) brief="$2"; shift 2 ;;
    --bucket) bucket="$2"; shift 2 ;;
    --task) task="$2"; shift 2 ;;
    --record) record="$2"; shift 2 ;;
    --worktree) worktree="$2"; shift 2 ;;
    --repo) repo="$2"; repo_set=1; shift 2 ;;
    --model) model="$2"; model_set=1; shift 2 ;;
    --provider) provider="${2:?empty provider}"; shift 2 ;;
    --effort) effort="$2"; shift 2 ;;
    --on) on="$2"; shift 2 ;;
    --machine-json) machine_json="$2"; shift 2 ;;
    --started) started="$2"; shift 2 ;;
    --) shift; capacity_flags=("$@"); break ;;
    --dry-run) dry=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

fail() { echo "cos-launch: $1" >&2; exit 1; }

[ -n "$title" ] && [ -n "$bucket" ] && [ -n "$task" ] || fail "--title, --bucket and --task are required"
[ -n "$started" ] || [ -s "$brief" ] || fail "brief missing or empty: $brief"
[ -f "$record" ] || fail "record not found: $record"
case "$bucket" in implement|review) ;; *) fail "bucket must be implement or review" ;; esac
[ "$repo_set" -eq 1 ] || fail "--repo is required: the area checkout or the lane's worktree"
if [ -z "$provider" ] && [[ "$model" != gemini-* ]]; then
  provider=claudeAgent
fi
if [ -z "$effort" ]; then
  case "$provider:$bucket" in
    claudeAgent:review|claudeWork:review) effort=xhigh ;;
    claudeAgent:implement|claudeWork:implement) effort=medium ;;
    *) effort=high ;;
  esac
fi
case "$provider" in
  claudeAgent|claudeWork) option_key=effort ;;
  codex) option_key=reasoningEffort ;;
  ""|antigravity|antigravity_2|antigravity_antigravity_2) option_key=thought_level ;;
  cursor) option_key="" ;;
  *) fail "no effort option known for provider '$provider'" ;;
esac
case "$provider" in
  claudeAgent|claudeWork) ;;
  *) [ "$model_set" -eq 1 ] || fail "--provider $provider needs --model" ;;
esac
if [ -n "$worktree" ] && ! [[ "$worktree" =~ ^[0-9a-f]{40}$ ]]; then
  fail "--worktree needs a full 40-character sha"
fi
[ -d "$repo" ] || fail "repo not found: $repo"
git -C "$repo" rev-parse --git-dir > /dev/null 2>&1 || fail "not a git repo: $repo"
if [ -z "$on" ] && [ "$bucket" = implement ] && [ -z "$worktree" ] &&
  [ "$(git -C "$repo" rev-parse --path-format=absolute --git-dir)" = "$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)" ]; then
  fail "--repo is the shared checkout; an implement lane needs its own worktree"
fi
[ -n "$started" ] || brief=$(cd "$(dirname "$brief")" && pwd -P)/$(basename "$brief")
record=$(cd "$(dirname "$record")" && pwd -P)/$(basename "$record")
# The machine is chosen with --on; a reading after -- would replace its budget.
for flag in ${capacity_flags[@]+"${capacity_flags[@]}"}; do
  case "$flag" in
    --machine-json|--machine-json=*) fail "--machine-json goes before --, with --on; after -- it would replace the machine's budget" ;;
  esac
done
if [ -n "$on" ] || [ -n "$machine_json" ] || [ -n "$started" ]; then
  [ -n "$on" ] && [ -n "$machine_json" ] || fail "--on and --machine-json go together, and --started needs both"
  [ "$provider" != claudeWork ] || fail "claudeWork sessions stay on this machine"
  [ "$dry" -eq 0 ] || [ -z "$started" ] || fail "--started records a session that runs; it does not go with --dry-run"
  # A session that already runs is recorded whatever changed since the start.
  if [ -z "$started" ]; then
    report_line='End with the report line as your final reply, then stop.'
    if grep -q 'End with exactly one message' "$brief" || grep -q 't3/bin/t3 thread send' "$brief" ||
      grep -Eq "t3 thread send[[:space:]]+[^[:space:]]+[[:space:]]+[\"']" "$brief"; then
      fail "brief for $on ends with a t3 thread send, which cannot reach this machine; end it with the report as the final reply"
    fi
    grep -qF "$report_line" "$brief" || fail "brief for $on lacks the report line: $report_line"
    if [ "$bucket" = implement ] && [ -z "$worktree" ]; then
      fail "an implement start on $on needs --worktree with a full sha that origin has"
    fi
    if [ -n "$worktree" ]; then
      grep -qF "$worktree" "$brief" || fail "brief for $on does not name $worktree; name the sha the session starts from"
      # Refresh first: a cached origin branch may be gone from origin.
      git -C "$repo" fetch --quiet --prune origin 2> /dev/null || fail "could not fetch origin in $repo; $on starts from origin"
      [ -n "$(git -C "$repo" branch -r --list 'origin/*' --contains "$worktree" 2> /dev/null)" ] ||
        fail "origin has no branch with $worktree; $on starts from origin"
    fi
    base="$worktree"
    if [ -z "$base" ]; then
      base=$(git -C "$repo" symbolic-ref --quiet --short refs/remotes/origin/HEAD) ||
        fail "origin has no default branch here; run git remote set-head origin --auto in $repo"
    fi
  fi
  capacity_flags=(--machine-json "$machine_json" ${capacity_flags[@]+"${capacity_flags[@]}"})
else
  grep -q 't3 thread send' "$brief" || fail "brief has no report line (t3 thread send)"
fi

# Opens the ledger row and appends the log line.
# $1: the thread id, for warnings; $2: the log line's start; $3: its middle,
# the reading (empty for a session already running on another machine).
record_start() {
  ledger=$(cd "$repo" && "$HOME/.local/bin/ledger-log" start --bucket "$bucket" --model "$model" --effort "$effort" --task "$task" | tail -n 1) || ledger=""
  [ -n "$ledger" ] || echo "cos-launch: WARNING no ledger id; open the row by hand for $1" >&2
  local line
  line=$(mktemp) || {
    echo "cos-launch: WARNING log line not written; add it with cos-log.py for $1" >&2
    return 0
  }
  printf '%s (ledger %s)%s. Task: %s\n' "$2" "${ledger:-none}" "$3" "$task" > "$line"
  python3 "$(dirname "$0")/cos-log.py" "$record" "$line" > /dev/null ||
    echo "cos-launch: WARNING log line not written; add it with cos-log.py for $1" >&2
  trash "$line" 2>/dev/null || true
}

if [ -n "$started" ]; then
  # The session already runs there: record it whatever the budget reads now.
  record_start "$started" "Started \"$title\" on $on thread $started" ""
  echo "ledger=${ledger:-none}"
  exit 0
fi

# One budget per machine, shared by every area.
budget=$("$(dirname "$0")/capacity.sh" ${capacity_flags[@]+"${capacity_flags[@]}"}) || fail "machine budget could not be read"
echo "$budget title=$title worktree=${worktree:-none}${on:+ on=$on}"
room=1
case "$budget" in "slots=0 "*) room=0 ;; esac
if [ "$dry" -eq 1 ]; then
  [ "$room" -eq 1 ] && echo "dry run: nothing started" || echo "dry run: nothing started; a real start would be refused now"
  exit 0
fi
[ "$room" -eq 1 ] || fail "no room on ${on:-this machine} now: $budget"
# Resolve automatic Gemini starts only after the budget check, on the launch machine.
if [ -z "$provider" ]; then
  [ -z "$on" ] || fail "for Gemini on $on, pass --provider from agy-route --provider-id on that machine"
  provider=$("$HOME/.local/bin/agy-route" --provider-id) || fail "Gemini account check failed"
  case "$provider" in
    antigravity|antigravity_2|antigravity_antigravity_2) ;;
    *) fail "unexpected Gemini provider from agy-route" ;;
  esac
fi
load=$(printf '%s' "$budget" | sed -n 's/.* load=\([0-9.]*\) .*/\1/p')
free=$(printf '%s' "$budget" | sed -n 's/.* free=\([0-9]*\)GiB .*/\1/p')

if [ -n "$on" ]; then
  options=$(jq -cn --arg k "$option_key" --arg v "$effort" 'if $k == "" then {} else {($k): $v} end')
  request="cos-$title-$(date -u +%Y%m%dT%H%M%S)"
  jq -cn --arg title "$title" --arg provider "$provider" --arg model "$model" \
    --argjson options "$options" --arg base "$base" --arg request "$request" \
    --rawfile message "$brief" \
    '{title: $title, clientRequestId: $request, message: $message,
      modelSelection: {instanceId: $provider, model: $model, options: $options},
      workspaceStrategy: {type: "worktree", baseRef: $base, startFromOrigin: true},
      notifyOnCompletion: true}' |
    sed 's/^/launch=/'
  echo "next: t3_thread_launch with these fields as printed (message is the brief), plus environmentId (the roster's T3 environment for $on) and projectId (this repo's project there, from t3_project_list); on a failure or a lost reply, retry once with the same clientRequestId; then run this command again with --started <the threadId it returns>"
  exit 0
fi

args=(thread start --title "$title")
[ -n "$worktree" ] && args+=(--worktree "$worktree")
args+=(--provider "$provider" --model "$model")
if [ -n "$option_key" ]; then args+=(--option "$option_key=$effort"); fi
args+=(--json . -)
out=$(cd "$repo" && "$HOME/.t3/bin/t3" "${args[@]}" < "$brief") || fail "thread start failed"
thread=$(printf '%s' "$out" | jq -r '.threadId // empty')
[ -n "$thread" ] || fail "thread start returned no threadId"

echo "thread=$thread"

record_start "$thread" "Started \"$title\" thread $thread" " at load $load, $free GiB free"
echo "ledger=${ledger:-none}"
