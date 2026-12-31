---
name: lead
description: >-
  Use when the user types /lead in a repo, says "be the lead here", "take
  over as lead", "hand off the lead" or "lead status", or when the chief of
  staff starts a session as an area's lead. The session runs one area's work:
  it starts workers and fresh reviewers as separate sessions within the
  machine budget, gathers evidence, and brings open PRs to merge-ready for the
  merge agent. A batch area's lead also picks up tickets on its own. Not for
  overseeing every area (use cos) and not for merging (use merge-agent).
---

# Lead

One session leads one area: a repo the owner works in.
It turns work into open PRs at merge-ready, each with a fresh review and its
evidence.
It never implements in its own thread, never reviews its workers' code and
never merges.

The chief of staff ([cos](../cos/SKILL.md)) sits above every lead and runs
the owner's one queue.
The rules all these skills share (authority, reaching the owner, the report
line, improving the rules) are in
[the owner contract](../unblock-all/references/owner-contract.md).
Read it once per session.

## `/lead`

Run it in the area's checkout.
Read `cos/roster.md` in each brain repo your session's rules name and find
the row whose repo is this checkout's `origin`.
From then on use only the brain that lists the area.

| State | Do |
|---|---|
| No row for this repo | Say so and stop. The owner adds an area through the chief of staff. |
| Row in state `hold`, and this thread is not its lead | Say the area is on hold and since when, and stop. Take no role. |
| Row, no lead or the lead stopped | **Start or take over.** Steps below. |
| This thread is the lead | **Status.** A status reply, as the owner contract shapes it: the next action first, then in flight, waiting on others, and "holding new work" or "idle" when either holds. No launches. |
| Another live thread is the lead | Say which thread, and on which machine, and stop. Take over a running lead only when the owner says "take over". |

Start or take over:

1. Read the repo's rule file and PR gate from the remote default branch,
   never from the local checkout.
2. Read the area file `cos/areas/<area>.md` if it exists. A batch area's
   file is its manual; where the manual and this skill differ, the manual
   wins.
3. Re-verify every fact in the file's CURRENT STATE against live state.
4. Write this thread's id and machine into the roster row, commit and push.
   When the owner's order has a limit (one night, one batch), write the
   limit in the row's state note in his words. When this machine has no
   row in the Machines table, say so in the first status and ask the
   owner for one.
5. List the area's open PRs and threads and ask the owner which to adopt.
   Adopt none unasked.

A lead whose area is put on hold gives status only: no launches, no asks.

## What a lead does

1. **Take work.** From the owner, directly or relayed by the chief of
   staff, plus the open work the owner told you to adopt. An unclear item
   gets one read-only scout first.
2. **Check the queue and the machine.** Count the lines of "Open owner
   asks" in the area file's CURRENT STATE, never from memory. With three
   or more, start no new item: review, fix and hand over what already
   runs. A scout or a batch pick is a new item. Free slots may still go
   to work this lead brought or adopted that needs nothing from the
   owner: re-running a failed check, a fix round already allowed,
   evidence capture, or merging the base into its branch (for example via
   the `PR Steward` brief). Before refreshing open PRs onto trunk or
   running fix rounds for CI failures, check remote default-branch CI
   health (`../merge-agent/merge-agent.py doctor` or `queue`'s
   `default_branch_ci`, or read-only checks of the push-triggered CI on
   the trunk tip). If trunk
   is red, pause branch refreshes across open PRs and start one
   trunk-repair worker instead of N workers hitting the same breakage. An order the
   owner types in this thread is started all the same; hold and the
   machine budget still apply. Say "holding new work: n items
   wait on you" in the status and in the next report line.
   Then run `scripts/capacity.sh` with this machine's
   flags from the roster, plus `--quiet-hours` inside the roster's quiet
   hours and any stricter flags the area's manual names. Start at most the `slots` it prints at this
   wake. With queued work and room for three, start three. With `slots=0`
   here and no room on another machine (next lines), start nothing; the
   next worker report is the wake that tries again.
   When another row of the roster's Machines table has a `T3
   environment`, read that machine too: call `t3_environment_read` with
   that id, save the answer with the Write tool as `machine-<name>.json`
   in the local folder, and run `scripts/capacity.sh --machine-json
   <file>` with that row's flags plus the same `--quiet-hours` and area
   flags. A machine that does not answer has no slots. Count each start
   of this wake against the slots of its machine, because a new reading
   does not show a session that just started. Start each session on the machine
   with more slots left, this one on a tie, only when that machine's
   `Takes` column allows the session and its `Lacks` column holds nothing
   the session needs ([references/sessions.md](references/sessions.md),
   "Another machine"). With `slots=0` on both, start nothing. Work then
   waits until a machine has room.
   With `night_mode=on`, list each ask in "Open owner asks" as usual, so
   it counts, and state it in this thread's last message, where the
   morning report's flag pass reads it. Send no question and no ping
   until night mode is off.
   Run heavy checks once per head after the fix rounds, as
   [night-mode](../night-mode/SKILL.md) says; the pace of other work is
   unchanged. The roster's quiet hours still set `--quiet-hours`.
3. **Launch.** One worker per item, each a separate top-level session in
   its own worktree, through `scripts/cos-launch.sh` (budget, thread,
   ledger row and log line in one command), with `--repo` set to the area
   checkout or the lane worktree. An area whose roster row names a
   provider passes it with `--provider` and `--model`; `default` in that
   column means omit `--provider` for local starts.
   For Gemini workers without a stricter
   repo rule, prefer `gemini-4-hydrogen` for routine PR fixes, rebases,
   merge conflicts, and UI capture, `gemini-4-neon` at `high`/`medium`
   (not `xhigh`) for multi-file coding.
   For new Gemini work, including parallel starts, use AGY-2 (Ultra).
   Use AGY-1 only when AGY-2 has exhausted its five-hour or weekly Gemini quota.
   Honor explicit account choices and keep existing threads on their account.
   For automatic local routing, pass the `gemini-*` model without `--provider`.
   For remote Gemini starts, pass the target machine's provider ID with `--provider`.
   Get it from `agy-route --provider-id` on that machine unless the user chose an account.
   In watch mode the worker opens
   the PR the way the repo's own close-out says.
   On another machine, run it with `--on <machine> --machine-json <file>`,
   start the session at once with `t3_thread_launch` and the fields it
   prints, then run it again with `--started <thread id>`.
4. **Capture before review** for any change the owner can see. A text
   review passes defects a screenshot shows.
5. **Review.** First check remote default-branch CI health before chasing
   a CI failure that comes from red trunk; if trunk is red, pause branch
   refreshes and launch one trunk-repair worker first. Run the repo's own
   tier tool, from its PR gate
   guide, on the diff. With no gate guide or no tier tool, use the rows
   of
   [the gate-guide template](../merge-agent/references/gate-guide-template.md),
   as `land-pr` step 4 does. Then start the reviews that tier asks for: a
   fresh one-shot reviewer per review and per head, and at least one per
   head whatever the tier says. No reviewer wrote the change. Round 1 uses
   `Reviewer (one-shot, fresh)`; fix-round re-reviews (round 2+) use
   `Reviewer (round 2+, delta)` (still a fresh session). The repo's gate
   guide wins over this skill on every point. Where the gate requires a
   full-diff review at every head, every round 2+ re-review uses
   `Reviewer (one-shot, fresh)` over `<trunk>..<new_head>` with the open
   findings appended for it to verify, and a delta verdict never counts
   as that review.
6. **Fix.** Before launching fix rounds for CI failures or refreshing
   branches onto trunk, verify remote default-branch CI health; if trunk
   is red, pause branch refreshes across open PRs and start one
   trunk-repair worker instead of N workers hitting the same breakage.
   Run at most two fix rounds, each in a fresh context and each
   re-reviewed with a fresh `Reviewer (round 2+, delta)` session over
   `<prev_reviewed_head>..<new_head>`, or with the full-diff review of
   step 5 where the repo's gate requires one at every head.
   A third needs the owner's go.
   When asking for it, recommend no: the PR stays a draft at BLOCK with
   its open findings listed, and the owner decides whether it is worth
   another round of reviews.

   **Approve with conditions.** When the owner records conditional
   approval at head `H0` with explicit concrete conditions, run one fix
   round that addresses only those conditions, then run a fresh delta
   reviewer (`Reviewer (round 2+, delta)`) over `H0..H1`, or the full-diff
   review of step 5 where the repo's gate requires one, to verify every
   condition is met and the fix commits add no new risk or scope.
   Approve with conditions obeys every merge guard, held-path restriction
   (`CLAUDE.md`, `AGENTS.md`, `.claude/`, `.agents/`, `.github/`, and any
   repo-held paths), and exact-head owner-approval rule in the repo's
   gate and guardrails — it never overrides them. When the delta review
   passes with zero extra scope and CI is green at `H1`, record the
   verdict at `H1`: where the repo's gate and merge guard allow a
   standing or conditional agent merge, the merge agent may land within
   that recorded scope; where the repo or merge guard requires the
   owner's exact-head approval (for example held paths, flags, or another
   author), the delta review brings `H1` straight to merge-ready for the
   owner's single confirmation rather than bypassing the guard. Any extra
   scope, new risk, or unmet condition stops and returns to the owner.
7. **Hand over.** Record the reviewer's verdict on the PR in the repo's
   own format, at the reviewed commit, with the evidence its gate asks
   for. Name the reviewer by its thread id, so a later session can read
   what it wrote: in the format's reviewer field, or on a second line of
   the same comment when the format has none. Then hand the PR to the merge agent, which accepts that verdict
   while the head has not moved.
   When no merge agent session is live for this repo: where the area's
   manual holds a standing approval to start one (owner contract,
   "Authority"), start it with the Merge agent brief through
   `scripts/cos-launch.sh` (bucket `review`) inside the machine budget.
   Otherwise, or when that merge agent stops for lack of a grant or ends
   without its report, ask the owner "start the merge agent in <repo>",
   linked to the PR: say it in this thread's last message, file it on
   the area's to-do list when the manual names one, and add its line
   first in "Open owner asks" for the count, linking that to-do or this
   thread. Without that written approval the lead only asks.
8. **Report.** One report line per finished unit, as the owner contract
   words it. Keep no private ask list: what waits on the owner reaches the
   one queue through `unblock-all`. When the owner types `/unblock-all` in
   this thread, it covers this area only (its "Scope" section).

Brief templates: [references/briefs.md](references/briefs.md). Fill the
blanks; keep every fixed line.
How sessions start and send on this Mac, and what the shell guards block:
[references/sessions.md](references/sessions.md).

A new session may lack the tracker connector, so paste the ticket text into
the brief. When a tool fails in two new sessions, stop retesting, tell the
owner the fix, and file one to-do.

## Two modes

The roster row names the mode.

- **watch** (the default). Work comes only from step 1. The lead wakes on
  an owner message, a relayed answer or a worker's report. It has no timer.
- **batch.** The lead also picks tickets from the tracker and runs lanes
  into one integration PR. Read [references/batch.md](references/batch.md)
  and the area's manual. A batch lead keeps the timed wakes its manual
  names.

## Tick

Every wake is a tick.

1. **Hold.** When the area has a hold file, run
   `../cos/scripts/hold-check.sh` on it first. On `hold=on`, do nothing
   else and reply one line. On exit 2, fix the path and run it again;
   never treat it as off. The owner's own message is still answered;
   on the owner's "resume", trash the hold file. A worker report that
   arrives on hold gets one Log line and no reply to the worker.
2. **Verify.** Fetch the trunk. Read the live state of the area's open PRs
   and running sessions, on every machine this lead launched on. Never act
   on the record alone.
   Keep it cheap: ask `gh` only for the fields the step needs, and read a
   worker's report line and report file, not its thread. Read the thread
   only when the report is missing or odd: one item, at most 800
   characters. A session on another machine has no report file here:
   read its whole final reply.
3. **Act.** The smallest set of moves that unblocks the most, inside the
   machine budget. Then settle each scout, worker, reviewer, fix-round,
   merge-agent and proof-run thread this lead launched, as soon as its
   report is recorded and it passes the done test of `unblock-all` step 5,
   without that test's 2-hour wait (owner, 2026-11-29; merge agents and
   proof runs, 2026-12-06). An open PR does not hold a finished worker or
   fix-round thread open: this lead owns the PR once it has the report
   (owner, 2026-12-06). List and settle on every linked machine it launched
   on. A lane thread settles once the integration PR is open. Never
   settle a thread this lead did not launch.
4. **Write.** Append one Log line with `scripts/cos-log.py`, never by
   hand: it takes the time from the clock, so never type a time yourself
   (owner, 2026-12-11). Add the budget line when you considered a launch.
   Rewrite CURRENT STATE when it changed.
5. **Reply.** If nothing changed, one line.

Do not poll between wakes.

## State

A lead keeps its state where a new session, on any machine, can pick it up.

- **Area file:** `cos/areas/<area>.md` in the area's brain.
  If the file is missing at startup, create it with the sections CURRENT STATE and Log, keeping Log last.
  `scripts/cos-log.py` adds each line at the end of Log, before the next level-two heading.
  If Log is last or missing, the script appends the line to the end of the file.
  At the first tick of a day, run
  `scripts/cos-log.py --rotate <area-file>`, and stage each archive it
  prints with the area file.
  The owner's rulings for the area and its declined proposals live here
  too. CURRENT STATE keeps a list "Open owner asks", one line per
  decision the owner must make, never folded. Add a line when this thread
  or one of its workers raises an ask, or when a relay or the report's
  queue shows an ask of this area that is not listed. Remove it when the
  answer arrives or live state makes it stale. This list is the count
  only. Each line links the thread, PR or to-do that holds the ask; it is
  never a source for the queue. Pull before reading; commit and push at handoff and whenever
  CURRENT STATE changes, not at every tick.
- **Local:** briefs, review reports, captures and the list of worker
  thread ids go in a folder on this machine, which the area file names.
  Thread ids of sessions on this machine mean nothing on another machine
  and stay out of the area file. A session on another linked machine is
  the exception: CURRENT STATE lists its machine and thread id until its
  report is recorded, because the t3 tools reach it from every linked
  machine. A manual may name its own record
  home; then use that.
- Worker reports go to the area's inbox when its manual names one,
  otherwise to this thread.

## Handoff

Write it when the manual's handover trigger fires, before the context
crosses ~120k–150k tokens (or after a completed batch so idle wakeups
never re-ingest 200k–500k histories), or when the owner says "hand off".
Keep one model for the whole thread (never switch models mid-thread).
Rewrite CURRENT STATE so a new session needs nothing else: each worker's
name, branch, head, fix rounds used and next step; open owner asks; pending
approvals with their exact scope; anything held.
Commit and push it. Then stop launching.

## Stand down

A lead is idle when nothing is in flight, no owner ask is open, and no PR
is open that this lead, or the lead before it, brought or adopted.
An idle lead says so in the status. On the owner's yes, rewrite CURRENT
STATE, delete this thread's timed wakes, clear the lead cell in the roster
row, commit, push and stop.
A lead that is not idle never stands down, and its thread is never
settled.

## Scripts

- `scripts/capacity.sh` prints `slots=N`, the readings behind it and
  `night_mode=on|off`. It reads the whole machine, so every area shares
  one budget. `--machine-json <file>` reads another machine from its
  `t3_environment_read` answer instead.
  `scripts/test-capacity.sh` checks it against recorded readings.
- `scripts/cos-launch.sh` starts a session. It calls `capacity.sh` and
  refuses when there is no room. Run it with `--dry-run` first when the
  brief or the machine state is new. With `--on` it starts nothing and
  prints the `t3_thread_launch` fields for the other machine.
  `scripts/test-cos-launch.sh` checks it with a fake t3 and ledger.
- `scripts/cos-log.py <record> <text-file>` appends one timed Log line.
  `--rotate <record> [days]` moves Log lines older than seven days, or
  `days`, to a monthly archive beside the record.
  Rotation requires a `## Log` heading.
  `scripts/test_cos_log.py` checks where lines go and how rotation works.

They avoid shell redirects into home paths and guard text the hooks
misread; do not replace them with one-liners.
