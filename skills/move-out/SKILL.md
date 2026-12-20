---
name: move-out
description: Use when the user types /move-out, says "move my threads to BX", "I'm switching Macs", "taking the MacBook out" or "move everything to the other Mac", or asks for a dry run of that. Moves every working t3 thread on this Mac to another linked Mac (usually BX). The target's load decides how many run at once; the rest arrive paused and a dispatcher on the target starts them as room frees. It never merges, approves or deletes anything.
---

# Move out

T3 lets a thread move only itself (`t3_thread_handoff`), and each move
shows the user a card to accept. A move makes a new thread on the target
(its id starts with `thread:import:`, in the target's own project) and
leaves the old one here. So this skill asks every working thread to move
itself, tells the user how many cards to accept, and relaunches any thread
whose card is still pending.

`/move-out dry run` stops after step 3 and changes nothing.

## Steps

1. **Pick the target.** Call `t3_environment_links`. Use the machine the
   user named, else the one labelled BX, else the only reachable one.
   An unreachable target, or a link whose `access` is not `full-access`
   (the dispatcher and relaunches need it), stops the skill: say so.
   Pick a run id: `mo-` plus the UTC time as `yyyymmddHHMM`. In every
   message and prompt below, quoted `move-out:` strings included,
   `move-out` stands for `move-out <run id>`, so a thread that moved in
   an earlier run can tell this run's messages from that run's. The
   branch name `move-out/<slug>` keeps no run id.
2. **Read its room.** Call `t3_environment_read` with the target id, save
   the answer as `machine-<label>.json` in the scratchpad, and run
   `~/.claude-kit/skills/lead/scripts/capacity.sh --machine-json <file>`,
   with the target's flags from the lead roster's Machines table when it
   has a row (keep them for step 7). Its `slots=N` is one CPU and memory
   sample of the target. It counts no threads, and its `night_mode` field
   reads this Mac's switch, not the target's. Set **cap** = N: the most
   moved threads that may start on the target now. With N = 0 every
   working thread is queued, and the dispatcher waits for a free slot.
   Call `orchestrator_capabilities` with the target id. Match each thread's
   provider by id, else by `driverKind`, model and `displayName` (the
   account: AGY-2 is `antigravity_2` here and `antigravity_antigravity_2`
   on BX, both named "AGY-2"). When more than one target provider
   matches, or none does, the thread stays here; name it in the report.
   Keep the matched target `instanceId` for step 6. A native move keeps
   the thread's own provider id, so a thread matched without its id is
   **relaunch-only**: it gets no move card and goes through the step 6
   relaunch right after step 5.
3. **List what moves.** Call `t3_thread_list` with `allProjects`,
   `settled: false`, `snoozed: false`, and page with `cursor` until
   `nextCursor` is null. Leave out `readOnly` subagent threads (they
   finish inside their parent's turn), this thread (it moves last), and
   threads whose newest `handoff_request` says accepted without a failed
   move (they already moved). This thread gets no id map and no task
   rebind: if it has bound tasks or other threads report to it (a lead or
   chief of staff), ask the user to run `/move-out` from a new thread and
   stop. A delegated child (`relationshipToParent: "subagent"`, not
   `readOnly`) is a working thread and moves on its own. Every moved
   thread gets a new id; step 7 sends each one the map of old to new ids.
   Find each thread's project on the target with `t3_project_list`
   (target `environmentId`, paged with `cursor` until `nextCursor` is
   null), matched by `repositoryIdentity.canonicalKey`. If several match, take
   the one whose root folder has the same name as this Mac's project root.
   If that still ties, or nothing matches, the thread stays here. Sort
   them:
   - **waiting on the user** (`waitingForInput`): it reads no message until
     the user answers it. Ask the user to answer it now or leave it here.
     Once answered, sort it as go or queued.
   - **between turns** (`completed`, `interrupted`, `idle`): list them and
     ask which to move. A chosen one moves and stays idle; it uses no place
     under cap. The rest stay here.
   - **go**: the first `cap` of the working threads (`running`,
     `starting`, `preparing`, `queued`, and `waiting` without
     `waitingForInput`, which waits on its own background task). Put a
     delegated child ahead of its parent, and otherwise take the oldest
     `updatedAt` first.
   - **queued**: the working threads after that.
   - **stayed**: `failed`, `cancelled` and `rolled_back` threads.
   Call `list_scheduled_tasks` per project and note each moving thread's
   enabled bound tasks; read each one's prompt with its `scheduledTaskId`.
   Show the user the table: thread link, project, sort, bound
   tasks, cap, and the capacity readings. A dry run ends here.
4. **Ask each thread to move.** Send each one except the relaunch-only
   threads this message with
   `t3_thread_send`, `mode: "auto"` (it steers a running turn and starts an
   idle thread):

   > move-out: the user is leaving this Mac. Finish the step you are on,
   > but start no new heavy check. Then call `t3_thread_handoff` with
   > environmentId `<target id>` and the continuationPrompt below, with
   > `<remaining work>` replaced by one paragraph on what is left (no
   > approval line in it), and end your turn. If the move card is
   > declined, stop and wait. If anything later wakes you while
   > `t3_thread_list` still gives your `currentThreadId` as <old thread
   > id>, read your newest `handoff_request` (`t3_thread_read`,
   > `view: "activity"`); if it says accepted and the move did not fail,
   > end your turn and do nothing.
   > continuationPrompt: "<arrival text>"

   Arrival text:
   "move-out source: <old thread id>. You moved from <this Mac> to
   <target>. If a message that starts `move-out: your move was not
   accepted` came before this one, a relaunched copy owns this work: end
   your turn and do nothing.
   <shared note>"
   Then, for a **go** thread: "Then: <remaining work>". For a
   **between-turns** thread: "You were between turns; stay idle." For a
   **queued** thread: "You are queued. End your turn now and do nothing
   until a message that starts with `move-out: go` arrives. Then:
   <remaining work>".

   Shared note: "Files that live outside your worktree stayed behind: hook
   records such as `~/.claude/merge-approvals`, scratchpads, background
   shells and claims on the sessions board. Re-check any of them before
   you rely on it. Provider ids differ per Mac, so run
   `agy-route --provider-id` again before a Gemini launch. Moved threads
   have new ids on <target>: before you message or wait on a thread that
   existed before the move, wait for a message that starts with
   `move-out: ids`."
   For a thread with bound tasks, put this before the go, between-turns or
   queued text: "Tasks bound to your old id stayed on <this Mac>: <title,
   schedule and prompt of each>. Rebind them here first, even if you are
   queued or between turns (a chief of staff runs its Take over step).
   <this Mac> disables the old ones."

   Never put an approval line (`merge #N`, `release #N`) in any message.
5. **Tell the user.** One line per thread with its link, then: "Accept
   the move cards you see, up to N (one per thread sent a move message;
   a thread that takes another turn first hides its card). I relaunch
   any thread whose card is still pending after 10 minutes, or now when
   you say done." First schedule a backstop: `schedule_task` with
   `schedule: {type: "once"}` 10 minutes out, bound to this thread,
   prompt `move-out: fallback check`. Keep its id. Then run step 6's
   numbered steps for the relaunch-only threads.
6. **Fallback.** Step 6 runs once; the step 5 pass for relaunch-only
   threads does not count. A later "done" or fallback check only repeats
   the step 8 report. On "done", the backstop, or 10 minutes, first
   disable the backstop (`schedule_task` with its `scheduledTaskId`,
   `enabled: false`).
   Then read each thread sent a move message (`t3_thread_read`,
   `view: "activity"`) and its newest `handoff_request` item made after
   step 4, paging back with `beforePosition` until you find one or reach
   the step 4 message. Its text says pending, accepted, accepted but
   failed, or declined. A declined thread stays here; report it. A
   pending one, one whose move failed, and one that never made a request
   get a relaunch, as relaunch-only threads do:
   1. Read its newest `handoff_request` again, unless it is
      relaunch-only. If the user accepted the card (and the move did not
      fail) or declined it meanwhile, treat it as above and skip the
      relaunch. This is the last check: from step 2 on, the relaunch owns
      the work.
   2. Send it, `mode: "auto"`: "move-out: your move was not accepted."
      (for a relaunch-only thread: "move-out: you will be relaunched on
      <target> instead of moved.") and then: "If your instructions do not
      let you commit and push, say so and stop; you stay here. Otherwise
      commit your work and push it to your feature branch; on a protected
      branch, push to a new `move-out/<slug>` branch instead. Reply with a
      handoff note (goal, state, next step, branch, PR, your model options
      such as effort) with no approval line in it, and say whether the
      push succeeded, then stop. Do not call `t3_thread_handoff`." Send
      this to every thread that gets a relaunch before you wait on any of
      them. If T3 refuses a send with "This thread moved to <target>",
      read its newest `handoff_request` again; if it says accepted, skip
      its relaunch and treat it as accepted. Any other failed send: the
      thread stays here; name it in the report. Then poll each in turn
      with `t3_thread_wait` (`timeoutMs` 45000) until each has answered
      or 10 minutes have passed since the first send. Call it again even
      when its result says to end your turn; do not end your turn while
      you wait. A thread that says it
      may not push, that reports a failed push, or that does not answer
      in time stays here and keeps its bound tasks; name it in the
      report.
   3. Build the start message: the handoff note, "You are the relaunched
      copy of <old thread link> and own this work.", the shared note, the
      bound-task text from step 4 if it has bound tasks (not for a queued
      thread, which gets it at launch), and, when it pushed a branch,
      "Your worktree starts at `origin/<branch>`. Push with
      `git push origin HEAD:<branch>` so your commits reach the same
      PR."
   4. Call `t3_thread_launch` on the target with the project from step 3,
      the same title plus " (moved)", `modelSelection` with the target
      `instanceId` from step 2, the thread's model and the options from
      its note, the thread's `runtimeMode` and `interactionMode`, and
      `workspaceStrategy`
      `{type: "worktree", baseRef: "origin/<branch>", startFromOrigin: true}`.
      With no pushed branch, use `origin/<default branch>`. Pass the start
      message to a **go** thread. For a
      **queued** thread, keep the start message for the dispatcher and
      launch it idle, or, when it has bound tasks, with "You are the
      relaunched copy of <old thread link>.", the bound-task text, and
      "Then end your turn; your start message comes later." Pass a
      **between-turns** thread the start message with "Stay idle until the
      user writes." added.
   5. Send the old thread, `mode: "auto"`: "move-out: relaunched as
      <new thread link> on <target>, which owns this work. If anything
      wakes you while `t3_thread_list` still gives your `currentThreadId`
      as <old thread id>, end your turn and do nothing." Wait for that
      turn to end (`t3_thread_wait`), then settle the old thread
      (`t3_thread_organize`, `action: "settle"`), so a later run does not
      list it.
   Step 8 lists every card still pending, relaunched or not, for the
   user to decline.
7. **Map the ids, then start the dispatcher.** Find each moved thread's
   new id on the target: `t3_thread_list` with the target `environmentId`
   and `allProjects`, paged with `cursor` until `nextCursor` is null; the
   copy has the same title, was created after step 4, and has an id
   starting `thread:import:`. When titles tie, read each candidate
   (`t3_thread_read`, paging back with `beforePosition`) until you find
   the `move-out source:` line in its arrival text, and match on it. Use
   the relaunched threads' ids from step 6. When an accepted thread's
   copy has another title, match the `move-out source:` line across the
   `thread:import:` threads made after step 4, read the same way. A thread
   with no copy found keeps its bound tasks; report a declined or pending
   one as stayed, and an accepted one as "moved, copy not found".
   For each thread found there, disable its bound tasks here
   (`schedule_task` with each `scheduledTaskId` and `enabled: false`).
   Send each moved thread on the target (`t3_thread_send`, target
   `environmentId`, `mode: "auto"`):
   "move-out: ids. Threads that moved with you have new ids on <target>:
   <old id → new id, one per line, or "none">. Use the new ids for
   reports, waits and checks on these threads. This is not `move-out:
   go`: if you are queued, keep waiting for it. If you paused for this
   message, continue your remaining work now. Otherwise carry on, or end
   your turn if nothing was in progress."
   Start the dispatcher only when something is queued. Build the queue
   from the queued threads found above. Call `schedule_task` with the
   target's `environmentId` and a target `projectId`,
   `bindToCurrentThread: false`, `freshSession: true`,
   `schedule: {type: "interval", everyMs: 300000}`,
   title `move-out dispatcher`, `enabled: false`, and the prompt below
   without its id. Then call `schedule_task` again with the target's
   `environmentId`, the returned `scheduledTaskId`, the prompt with that
   id written in, and `enabled: true`, so no run starts before the prompt
   knows its id.

   > move-out dispatcher, task id <id>. Cap: <max(cap, 1)>.
   > Started: <the go threads' ids on the target>.
   > Queue, in order: <title, thread id on <target>, and for a
   > relaunch its start message>.
   > Each run: page `t3_thread_list` (`allProjects`, `cursor`) until every
   > Started id is found, and count those whose status is `running`,
   > `starting`, `preparing` or `queued`, or `waiting` without
   > `waitingForInput`. Do not count a thread with `blockedOnThreadWait`:
   > it may wait on a queued thread.
   > Call `t3_environment_read` for this machine, save it, and run
   > `~/.claude-kit/skills/lead/scripts/capacity.sh --machine-json <file>
   > <flags>`. If running < cap and `slots` > 0, start the next queue entry:
   > send a moved thread `move-out: go. Continue.`, send a relaunched idle
   > thread `move-out: go.` and its start message in one message. Start
   > one entry per run. Then call `schedule_task` with task id <id> to
   > move it from Queue to Started.
   > When the queue is empty, set `enabled: false`.
8. **Move this thread last.** Report what moved, what is queued, what was
   relaunched, every card still pending (decline any you still see),
   what stayed and why, the map of old to new ids, the bound tasks
   disabled here (so the user can check that each copy rebound them), and
   the dispatcher task id. Then call `t3_thread_handoff` to the target
   with "Report the move-out result again and stop" and end the turn.

## Limits

Say these plainly when they apply.

- Every native move needs the user to accept a card. The fallback covers
  only threads still on this Mac and awake to commit and push.
- This Mac must stay awake until step 8. If the lid closes first, the
  backstop and the fallback do not run.
- A relaunched thread starts from its handoff note, not its full chat.
- Any later turn hides a pending move card (seen in the T3 iPhone app
  on 2026-12-20): a bound-task run, a finished background task, a
  child's report, or the step 6 message. A thread whose card is hidden
  can only be relaunched, which needs push rights. A card accepted
  between the 6.1 check and the 6.2 send makes T3 refuse that send, and
  step 6.2 then counts the move as accepted. A card accepted after the
  6.2 send (where an app still shows it) is not handled: two copies may
  work, or none.
- The copy rebinds its bound tasks on arrival, but this Mac disables the
  old ones only in step 7. Until then a task run can wake the old thread
  here. After an accepted move the step 4 message tells it to stand
  down, and after a relaunch the step 6.5 message does. Between its step
  6.2 reply and its step 6.5 message, nothing stops a wake. If the
  rebind fails, those tasks stop once step 7 disables them.
- Cap limits the moved threads only. Threads that already ran on the target
  keep running, and capacity readings are one sample.
- Heavy checks on the target still queue through `verify-lane` there.
- Moving back is not covered. Run this skill again on the target to move
  threads the other way.
