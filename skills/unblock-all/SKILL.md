---
name: unblock-all
description: >-
  Use when the user types /unblock-all, says "unblock" with no scope,
  "bring up my decisions", "what needs me" or "settle the done threads", when a chief of staff report runs its flag pass,
  or when a check finds t3code threads waiting on the user. Sweeps every
  thread, this one included, or only one area's when an area is named
  (/unblock-all <area>) or it runs in that area's lead: answers what
  standing decisions already cover,
  files the rest on the user's to-do list (flag mode) or asks them one by
  one with AskUserQuestion, each with a recommendation (ask mode), relays
  the answers and settles finished threads. For this thread only, use
  unblock-here.
---

# Unblock all

One pass over every thread that waits on someone, in every area or in one
("Scope" below). Each ask becomes an answer the thread can act on, or one
short question for the user.
`unblock-here` is the same pass for the current thread only.
`unblock-decisions` and `unblock-threads` are old names for this skill.
The Hermes and Grok Bot version of this pass has the same name in
`~/.secretary-skills`; this one uses the t3code MCP tools from a Claude Code or
Codex session, and the `t3` CLI where those tools are missing (step 1).
Areas are listed in `cos/roster.md` of the brain repos your session's
rules name; each row names the area's repo, its state and its manual.
For an area whose manual has an "Unblock pass" section, read that section
before collecting.
An item belongs to the area whose repo owns its thread's checkout, its PR
or its ticket, whichever thread reports it.
**An area whose roster row is in state `hold` is skipped in both modes:**
send nothing to its threads, write nothing to its to-do list or board, ask
nothing about it and list none of its items. Count its waiting threads in
one "on hold: <area>, n waiting" line.
Triage and question wording follow
[the decision rules](references/decision-rules.md).
The rules shared with `cos`, `lead`, `merge-agent`, `land-pr` and
`unblock-here` are in
[references/owner-contract.md](references/owner-contract.md).

## Modes

- **ask** (default when the user runs it). Steps 1 to 5 below. Start with
  this thread's own open decisions (step 1 of
  [unblock-here](../unblock-here/SKILL.md)), then sweep the
  other threads. When the user runs it inside the thread that owns the
  next step (a lead for its own area, the chief of staff for the roster),
  act on that answer there instead of relaying it to yourself.
  The reply keeps one "risks:" line, outside the 8 lines and left out
  when it is empty: free disk under the machine row's `--min-free-gib`
  (`../lead/scripts/capacity.sh` with the machine row's flags prints free
  disk), each `t3` call that timed out or hung,
  and each PR conflict found in triage, with its files.
- **flag** (`/unblock-all flag`, or a chief of staff report). Steps 1 and 2
  only, then:
  - answer bucket 1 and act on bucket 2 as usual;
  - put every bucket 3, 4 and 5 item on its area's to-do list once, with a
    link and the minutes it takes (skip an item already listed there); an
    area whose manual names no to-do list gets its items in the "Needs you"
    list only, never on another area's list;
  - send each bucket 6 item back to its thread; never file it as a to-do,
    and count them in one "sent back for evidence: n" line of the list
    (outside the 8 lines; left out when n is 0);
  - the chief of staff runs "Pins" below, before it settles anything;
  - only the chief of staff settles in this pass, per step 5.
    Outside the 8 lines, name each settle in "settled: n", including
    tick settles since the last report. All sessions name remaining
    candidates in "looks finished: n" per step 5;
  - ask nothing and never call `AskUserQuestion`;
  - Before each inbox update, read the live state of every PR and approval card listed, and drop the ones that are merged or closed.
  - end with one "Needs you" list across every area in scope. A pass over
    every area is the owner's one queue. Order: what blocks running work first, then reviews that are
    ready with their evidence, then the rest, oldest first. Each line: the
    area, the item in plain words, a link, a recommendation and the
    minutes it takes. Show at most 8 lines and count the rest;
  - an item that has stood unchanged in the list for three days and
    blocks nothing that runs moves to one "parked: n" line that names
    each in a few words with its link. It comes back when its facts
    change or the owner asks for it. A secret that may be exposed and
    anything with a date are never parked;
  - send a ping only if the area's manual has a ping rule that allows one
    at this hour;
  - the chief of staff runs this mode at each scheduled report and uses
    the list as the report's queue, so the report and the to-do lists
    never disagree.

## Scope

`/unblock-all [flag] [<area>]`. The scope is exactly one area, or
every area together with the items that belong to none.

- **An area is named:** that area only, from any thread. Match the word to
  the Area column of the rosters: the exact name first, else the one area
  whose name starts with it. When several start with it, or none does, name
  the areas and stop. `all` means every area.
- **No area is named:** every area, except in the thread a roster row names
  as an area's lead (not another role the row mentions). There it means
  that lead's area. The chief of staff covers every area, whatever group
  or project its thread sits in, and its scheduled reports never take a
  scope.
- **The one area is on hold:** say so in one line and stop.

A pass over one area follows every step below, with these limits:

- Keep only items that belong to the area, by the rule at the top. Before
  reading any thread, drop those whose project is another area's repo,
  unless the list row links a PR in this area's repo or the thread is
  this area's lead or holder, or the chief of staff. Read the rest,
  threads in a scratch project included. When a thread's
  checkout, PR and ticket do not settle its area, leave it out and count it
  in one "area unclear: n" line, outside the 8 lines. This thread's own
  open decisions count only when they belong to the area.
- It is a partial sweep. The count line names the area. Never write
  "nothing needs you". Write "nothing in <area> needs you" only when every
  source was read and "area unclear" is 0. Never write
  `last-settle-sweep.txt`, and never update the queue page.
- When the owner runs it, ask (or in flag mode list) the area's open
  decisions in that thread, even one the chief of staff record already
  lists. The
  answer logged in the area's record takes it off the one queue.

## 1. Collect

Do this before asking anything.

- `t3_thread_list` with `allProjects`, `settled: false`, `includeSubagents:
  true`, `limit: 100`, then the next page with `cursor`. The result overflows
  to a file; filter it with jq, never read it whole:
  `jq -s '[.[].threads[]] | map(select(.parentThreadId == null))'`.
  Only top-level threads carry asks. Child threads belong to their parent.
  Run the same list on every linked machine (`t3_environment_links`, then
  `environmentId`); the settle sweep covers them too (owner, 2026-12-06).
- Without the t3 MCP tools, use the `t3` CLI (`~/.t3/bin/t3`), each call
  under `timeout 60` (GNU coreutils; `gtimeout` on some Macs):
  - There is no `t3 project list`. Take the projects from the Areas rows
    of each roster (the folder a row names, or its repo's checkout on this
    machine), from each folder in `~/.t3/projects`, and from the project of
    each thread a roster row names as lead or holder
    (`t3 thread show <id> --json` gives `.thread.projectId`; `--project`
    takes a project id).
  - `t3 thread list --project <path-or-id> --json`, keeping
    `settled == false` and `parentThreadId == null`. If the CLI reports
    "No T3 Code project matches" for a roster folder, name that folder
    in the "not covered:" line. Do not count it as empty.
  - `t3 thread show <id> --json --messages 3` for each kept thread: read
    its last messages and `.thread.pendingRequestCount`. CLI messages carry
    no time, so a thread counts as "you are in it" only when its newest
    message has role `user` and its `updatedAt` is under 15 minutes old.
  - The CLI cannot show a pending request's question or pick its options.
    Link the thread. The CLI cannot settle threads.
    List "looks finished" candidates per step 5. The CLI reads this
    machine only: each linked machine
    (`t3 environment list`) is not covered, and so is any project that no
    row, folder or named thread leads to.
- Also read these sources where this session has a tool for them; a source
  with no tool, or whose call fails or is refused, is not covered:
  - Claude Code sessions in `list_sessions` (the Claude Code remote tools),
    cloud and bridged alike. Keep a row only when it is not archived and
    either it carries `post_turn_summary.needs_action`, or its
    `status_bucket` ends in `BLOCKED`, `FAILED` or `REVIEW_READY` and its
    `updated_at` is later than its `created_at`. Read a kept row's last
    turn with `list_events` (`session_id` from the row, `limit: 100`).
    Look for `assistant` and `result` events in the reply.
    Skip this session's own row. Page `list_sessions` with `after_id` until
    `has_more` is false;
  - Cowork sessions: the same `list_sessions` with tags `cowork-local` and
    `cowork-remote`. The tool refuses that filter for some callers; then
    Cowork is not covered;
  - Duet tasks and channels, through a Duet tool.
- An ask from a `list_sessions` row or a Duet task goes in bucket 5 in
  both modes: link it for the user to answer there, with the answer that a
  standing decision or your own call gives. When it fails the bucket 6
  test, name the evidence it lacks in the same line. This skill sends
  nothing to those sessions.
- Also read every thread a roster row names as lead or holder, whether it
  is settled or not (owner, 2026-12-08).
- For each top-level thread, read the tail: `t3_thread_read` with
  `afterPosition: itemCount - 15`, `limit: 3`, `maxCharsPerItem: 4000`,
  `runLimit: 1`. Positions follow `itemCount`, so this lands on the last
  messages. If the last item is a short progress line, read a few items
  further on.
  Skip the read for a thread whose `updatedAt` and `pendingRequestCount`
  match the last pass: reuse its triage from the local file of step 5.
- A thread whose newest user message is under 15 minutes old is being
  driven by the user right now. List it as "you are in it" and ask nothing
  about it.
- A thread with `pendingRequestCount > 0` has an approval or question waiting
  in its UI. Read it with `t3_pending_request` if available; otherwise link
  the thread and tell the user to answer it there.
  Never answer a merge approval question (`merge <repo>#<N> at <head>?`)
  with `respond`, even when a standing decision seems to cover it. Only the
  user's own click counts, so link the thread for them.
- Status `completed` only means the last turn ended. Read the message. A thread
  is waiting when it asks someone to pick, approve or supply something ("pick
  one", numbered options, "waits on you", "for you", "I've stopped").
- Flag a session that needs the user's attention even when it asks nothing:
  - status `failed`, `interrupted` or `cancelled` on a thread the user drives
    or that owns an open PR;
  - a thread the user drives that stopped with work unfinished (its last
    message names a next step that waits on nobody else);
  - a running thread whose `updatedAt` is over 30 minutes old (likely stalled);
  - a thread that reports an account, budget or machine limit;
  - a thread that reports a tool or connector it needs is missing or asks
    for sign-in. Name the tool and the fix once; do not retest it in new
    sessions after two failures.
- Also collect: open PRs waiting on the user (flagged for owner review,
  CONCERN or BLOCK findings), the area's owner to-do and ask lists (see the
  area's manual; a lead's "Open owner asks" list is a count, not a
  source), open PRs from a bot that nobody has touched for 7 days,
  as one line per area with a count, and earlier questions you asked the
  user that are still unanswered in this session or in the session's own
  progress record.
- Also collect open PRs in an active area that no unsettled thread owns;
  list each as ownerless.
- A top-level thread settled since the last pass, not by this session:
  read its last message once. Its open asks leave the queue and are
  counted once in a "dropped with a settle: n" line that names each in a
  few words. Four kinds stay, as ownerless items answered in the chief
  of staff thread: a secret that may be exposed, an open PR, anything
  with a date, and an unanswered rule proposal.
- Count what each source returned before you triage. A source that returns
  nothing (no threads, no to-dos, no PRs) is re-read once another way before
  you treat it as empty.
- Name each source you could not read (no tool, an error, a refusal, a
  timeout, a machine that did not answer) in one "not covered:" line of the
  reply, outside the 8 lines, in both modes. After a partial sweep, never
  write "nothing needs you": say what the sweep found, and keep the "not
  covered:" line.

## 2. Triage each ask

Follow "Triage each ask" in [the decision rules](references/decision-rules.md).

## 3. Present one batch

Follow "Present one batch" in the same file.
Ask in the thread the user is in whenever a click or a word is enough.
This includes a same-machine merge that the merge guard lets the user
approve by a click, asked in the exact one-click form
(`merge <repo>#<N> at <full head>?`, options `Approve merge #<N>` and
`Not now`, with no "(Recommended)" marker), alone in its call.
For merges, follow "Asking the owner to land a PR" in
[the owner contract](references/owner-contract.md). Never ask locally when
the merging session runs on another machine.
Send the user to another thread only for hands-on work, an other-machine
merge, or where the repo's own rules, a question already waiting there, or
a source this skill cannot send to (`list_sessions`, Duet) require it.

## 4. Relay the answers

As soon as the user answers, and before the final reply:

- Send each answer straight to the thread that asked, or to its lead when
  a lead or another coordinating thread runs the workers (send to the
  lead, not to its workers).
  Never route an answer through an inbox thread.
  Tell the lead about anything you changed in its workers' threads
  (settles, closed to-dos).
- An answer that needs no action ("keep", "leave it") still goes to the
  thread that listed the item, so it stops listing it.
- Include the user's words, the option text they picked, and any limit that
  still applies. When the user typed their own answer, quote it word for word.
  Add no action, target or scope that the option text did not name.
  Never write or relay a merge or release approval line in a message to
  another session.
- Check and send to one target at a time. Never batch the checks.
  Send only if a fresh read shows `.thread.pendingRequestCount` is 0.
  With MCP, call `t3_thread_read` immediately before that target's
  `t3_thread_send` (mode `auto`). With the CLI, run the check and send
  in one command per target, as shown in "A send can answer a pending
  question" in [the owner contract](references/owner-contract.md).
- Check each reply to see whether the thread started or queued the message.
  `Answered.` (or `delivery: "answered"` with `--json`)
  means the CLI used the message as the answer to a question.
  Report the misdelivery to the owner at once and link the thread.
  Never give the time of the user's answer unless you read the clock when it
  arrived; otherwise write "in this pass".
- Log each decision once in the area's decision record, as "Log the
  answer" in [the decision rules](references/decision-rules.md) says, and
  give the lead the line's time stamp, so it does not log it again.
- Keep one area's content out of another area's record.
- A decision that becomes a standing rule goes into the project's
  standing-decision index when that file is in your write scope; otherwise list
  it for the user.
- Skipped decisions stay open and are not re-asked in the same session unless
  they block everything.

## Pins

The top of the owner's T3 Code sidebar is for what waits on them, so a pin
says "this waits on you". A pin on a thread in a group brings the whole
folder to the top. A thread pins itself when it needs the owner. This step
catches the ones that did not, and clears the pins that are done.
Only the chief of staff runs it, its scheduled reports included, and only
over every area. It runs in both modes after triage and, in ask mode, again
after the relays. Any other session changes no pin but its own.

`pins.txt` in the local folder holds one line per ask this step pinned: the
environment id, the thread id and the ask in a few words.

- **First unpin.** For each line whose ask no longer waits on the owner (it
  was answered, or live state made it stale: the PR merged, the item
  closed), remove the pin if it is still there, then delete the line. Keep
  the line when this pass could not read the thread or the unpin failed.
  Do the same for a pin the thread set itself, when its activity shows that
  it set a pin and has not removed it since.
- **Then pin** each top-level thread whose own ask is in bucket 3 or 5, or
  in bucket 4 with a message the owner has yet to send, with
  `t3_thread_organize` action `pin`, and add its line. Skip a thread that:
  - is already pinned, or has a line for the same ask (the owner removed
    that pin);
  - belongs to an area on hold;
  - is running, or waits on its own background work, with no pending request;
  - is being driven by the owner;
  - was launched by a lead, which carries its ask, unless the owner must
    answer in that thread. Read its first message to tell.
- Every other pin is the owner's, and so is one you are unsure about.
  Leave it. Change no pin in an area on hold.
- Without the t3 MCP tools, change no pin.

## 5. Log and settle

- Log each decision in the session's progress record: time, thread, question,
  answer, who decided.
- The done test: the thread is not running, has no pending request, has
  not moved for 2 hours, its last message asks nothing, and it has no
  work of its own left. An open PR alone does not keep a thread open
  (owner, 2026-12-19). A thread still has work while it waits on a code
  review or a review fix, watches or babysits a PR, or waits on the merge
  agent to land its PR. Otherwise it settles with its PR still open, and
  step 1 lists that PR as ownerless. The 2-hour wait holds only for a
  thread the owner started; a thread an agent started skips it once its
  final report is recorded (owner, 2026-12-06). A finished worker or
  fix-round thread that a lead launched passes even while its PR is
  open, once the lead has its report: the lead owns that PR.
- The chief of staff skips a Mac on ticks only if swept less than
  30 minutes ago. A full pass never skips it (owner, 2026-11-29).
  After a complete sweep and re-list, run this in the local folder
  with `machine` set to that Mac's name (owner, 2026-12-28):
  `printf '%s %s\n' "${machine:?}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> last-settle-sweep.txt`
- Consider only top-level threads outside the never-settle list.
  Under the owner's standing approval, the chief of staff settles and
  records done threads unless pinned or carrying an open ask.
  In a pass over every area, first remove a pin that "Pins" lets it
  remove, and its line. Any pin that is left holds the thread.
  For a replaced thread, wait for the successor to confirm takeover
  instead of waiting two hours (owner, 2026-12-28). For a lead or holder,
  the roster row must already name the successor.
- "Looks finished" means a done or apparently done candidate left
  unsettled without a decision. The chief of staff tracks these by id
  in local triage (owner, 2026-12-28). On the second consecutive listing
  on that Mac, read more history once, even if unchanged. Settle if done
  and unpinned. For a pin, open ask or remaining doubt, ask the owner
  one clear question instead. Use "Needs you" in flag mode.
  During a chief of staff or area hold, keep the question pending in
  local triage. Ask it on the first sweep after both holds clear.
  Stop relisting only after settling the thread or asking the question.
- Keep that sweep cheap. Filter on the thread list alone first (status,
  pending requests, `updatedAt`, roster names, the never-settle list), and
  read only the threads that pass: one item each, at most 800 characters.
  Keep a local file with one line per thread read: its id, `updatedAt`,
  `pendingRequestCount` and triage (done or not, and its ask in a few
  words). Except for the second listing above, reread only when
  one of those two fields changes.
- A lead settles the threads it launched, as the lead skill's Tick says.
- Any other session never settles on its own judgment. It lists the
  threads that pass the done test and asks the user before settling any.
  It settles only the ones they name, with `t3_thread_organize` action
  `settle`.
- Never settle: a thread still running or waiting, a recurring loop (a cleanup
  or watch thread that ticks), a thread whose PR still needs its capture, fix
  or report, a thread on hold for someone else, a thread a roster row names
  as the lead or the holder, this thread, or a child thread
  whose parent is another session you do not own.
- Re-list with `settled: false`, filter to top-level threads, and report the
  settled count from that list, not from memory.

## Guardrails

- Every send to a thread, in both modes and every step (a bucket 1 answer,
  a bucket 2 call, a bucket 6 send-back, a relay), follows "A send can
  answer a pending question" in
  [the owner contract](references/owner-contract.md).
- No secrets in any thread message.
- Do not poll threads or children; read them when this pass runs or when a
  completion wakes you.
- Rules that need explicit approval (tracker writes under the user's name, PR
  comments on someone else's PR, merges) still need it; a relayed "1" covers
  only the exact action, target and scope the option named.
