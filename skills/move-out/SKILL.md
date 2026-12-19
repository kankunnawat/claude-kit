---
name: move-out
description: Use when the user types /move-out, says "move my threads to BX", "I'm switching Macs", "taking the MacBook out" or "move everything to the other Mac", or asks for a dry run of that. Moves every working t3 thread on this Mac to another linked Mac (usually BX). The target's load decides how many resume at once; the rest arrive paused and a dispatcher on the target starts them as room frees. It never merges, approves or deletes anything.
---

# Move out

T3 lets a thread move only itself (`t3_thread_handoff`), and each move
shows the user a card to accept. So this skill asks every working thread to
move itself, tells the user how many cards to accept, and relaunches any
thread whose card was not accepted.

`/move-out dry run` stops after step 3 and changes nothing.

## Steps

1. **Pick the target.** Call `t3_environment_links`. Use the machine the
   user named, else the one labelled BX, else the only reachable one.
   An unreachable target stops the skill: say so.
2. **Read its room.** Call `t3_environment_read` with the target id, save
   the answer as `machine-<label>.json` in the scratchpad, and run
   `~/.claude-kit/skills/lead/scripts/capacity.sh --machine-json <file>`.
   Its `slots=N` is how many moved threads may resume at once. It already
   counts the target's running threads, memory and CPU pressure, and night
   mode.
   Call `orchestrator_capabilities` with the target id. Match each thread's
   provider by id, else by `driverKind` and model: the same Antigravity
   account can have a different id on each Mac. A thread whose provider
   and model the target lacks stays here; name it in the report.
3. **List what moves.** Call `t3_thread_list` with `allProjects` and
   statuses `running`, `starting`, `preparing`, `queued` and `waiting`.
   Leave out subagent and `readOnly` threads (they finish with their
   parent), settled and snoozed threads, and this thread (it moves last).
   Sort them:
   - **waiting on the user** (`waitingForInput`): move, never resume, use
     no slot.
   - **go**: the first `slots` of the rest, oldest `updatedAt` first.
   - **queued**: everything after that.
   Show the user the table: thread link, project, sort, and the slot count
   with its readings. A dry run ends here.
4. **Ask each thread to move.** Send each one this message with
   `t3_thread_send`, `mode: "steer"` (a running turn reads it between tool
   calls; an idle thread starts on it):

   > move-out: the user is leaving this Mac. Finish the step you are on,
   > but start no new heavy check. Then call `t3_thread_handoff` with
   > environmentId `<target id>` and the continuationPrompt below, with
   > `<remaining work>` replaced by one paragraph on what is left, and end
   > your turn. If the move card is declined, stop and wait.
   > continuationPrompt: "<arrival text>"

   Arrival text for **go** and **waiting** threads:
   "You moved from <this Mac> to <target>. Files that live outside your
   worktree stayed behind: hook records such as `~/.claude/merge-approvals`,
   scratchpads, background shells and claims on the sessions board.
   Re-check any of them before you rely on it. Provider ids differ per Mac,
   so run `agy-route --provider-id` again before a Gemini launch.
   Then: <remaining work>"
   For a waiting thread, add: "You were waiting on the user; keep waiting."

   Arrival text for **queued** threads: the same, then "You are queued.
   End your turn now and do nothing until a message that starts with
   `move-out: go` arrives."

   Never put an approval line (`merge #N`, `release #N`) in any message.
5. **Tell the user.** One line per thread with its link, then: "Accept N
   move cards. I relaunch any card you have not accepted in 10 minutes,
   or now when you say done." Schedule a backstop: `schedule_task` with
   `schedule: {type: "once"}` 10 minutes out, bound to this thread, prompt
   `move-out: fallback check`.
6. **Fallback.** On "done", the backstop, or 10 minutes, list this Mac's
   threads again. A sent thread whose newest `handoff_request` item
   (`t3_thread_read`, `view: "activity"`) still has `status: "waiting"`,
   or that never made one, gets a relaunch:
   1. Send it, `mode: "steer"`: "move-out: your move was not accepted.
      Commit your work, push it to your feature branch (never a protected
      branch), reply with a handoff note (goal, state, next step, branch,
      PR), and stop." Wait for that turn with `t3_thread_wait`.
   2. Find the same repo on the target with `t3_project_list`. No match:
      leave the thread here and name it in the report.
   3. Call `t3_thread_launch` on the target with that project, the same
      title plus " (moved)", the thread's model, and `workspaceStrategy`
      `{type: "worktree", baseRef: "origin/<branch>", startFromOrigin: true}`.
      The message is the handoff note, the arrival text, and "First check
      out `<branch>` so pushes reach the same PR." For a **queued** thread,
      omit the message and keep the note for the dispatcher.
   A thread with nothing to push (no repo, or the note says no changes)
   relaunches the same way without `workspaceStrategy`.
7. **Start the dispatcher**, only when something is queued. Call
   `schedule_task` with the target's `environmentId`,
   `schedule: {type: "interval", everyMs: 300000}`, `freshSession: true`,
   title `move-out dispatcher`, and a prompt that holds the queue in order
   (title, old thread id, and for a relaunched thread its new id and
   handoff note) and says:

   > Each run: call `t3_environment_read` for this machine, save it, and run
   > `capacity.sh --machine-json` on it. For each of the first `slots`
   > queue entries, find the thread on this machine (`t3_thread_list`, by
   > id, else by title). Send a moved thread `move-out: go. Continue.`;
   > send a relaunched idle thread its handoff note. Skip an entry not
   > here yet. Then update this task's prompt with `schedule_task` and its
   > `scheduledTaskId` to drop the started entries. When the queue is
   > empty, set `enabled: false`.
8. **Move this thread last.** Report what moved, what is queued, what was
   relaunched, what stayed and why, and the dispatcher task id. Then call
   `t3_thread_handoff` to the target with "Report the move-out result
   again and stop" and end the turn.

## Limits

Say these plainly when they apply.

- Every native move needs the user to accept a card. The fallback covers
  only threads still on this Mac and awake to commit and push.
- This Mac must stay awake until step 8. If the lid closes first, the
  backstop and the fallback do not run.
- A relaunched thread starts from its handoff note, not its full chat.
- `slots` counts new sessions. Threads already running on the target keep
  running; moved go threads can push its load past the budget until they
  finish a turn.
- Heavy checks on the target still queue through `verify-lane` there.
- Moving back is not covered. Run this skill again on the target to move
  threads the other way.
