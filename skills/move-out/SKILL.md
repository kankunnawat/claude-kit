---
name: move-out
description: Use when the user types /move-out, says "move my threads to BX", "I'm switching Macs", "taking the MacBook out" or "move everything to the other Mac", or asks for a dry run of that. Moves every working t3 thread on this Mac to another linked Mac (usually BX). The target's load decides how many run at once; the rest arrive paused and a dispatcher on the target starts them as room frees. It never merges, approves or deletes anything.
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
   `~/.claude-kit/skills/lead/scripts/capacity.sh --machine-json <file>`,
   with the target's flags from the lead roster's Machines table when it
   has a row. Its `slots=N` is one CPU and memory sample of the target. It
   counts no threads, and its `night_mode` field reads this Mac's switch,
   not the target's. Set **cap** = max(N, 1): the most moved threads that
   may run on the target at once.
   Call `orchestrator_capabilities` with the target id. Match each thread's
   provider by id, else by `driverKind` and model: the same Antigravity
   account can have a different id on each Mac. Keep the matched target
   `instanceId` for step 6. A thread whose provider and model the target
   lacks stays here; name it in the report.
3. **List what moves.** Call `t3_thread_list` with `allProjects` and
   statuses `running`, `starting`, `preparing`, `queued`, `waiting` and
   `idle`, and page with `cursor` until `nextCursor` is null. Leave out
   subagent and `readOnly` threads (they finish with their parent),
   settled and snoozed threads, and this thread (it moves last).
   Sort them:
   - **waiting on the user** (`waitingForInput`): it reads no message until
     the user answers it. Ask the user to answer it or leave it here.
   - **idle**: move, never resume, use no place under cap.
   - **go**: the first `cap` of the rest, oldest `updatedAt` first.
   - **queued**: everything after that.
   Show the user the table: thread link, project, sort, cap, and the
   capacity readings. A dry run ends here.
4. **Ask each thread to move.** Send each one this message with
   `t3_thread_send`, `mode: "auto"` (it steers a running turn and starts an
   idle thread):

   > move-out: the user is leaving this Mac. Finish the step you are on,
   > but start no new heavy check. Then call `t3_thread_handoff` with
   > environmentId `<target id>` and the continuationPrompt below, with
   > `<remaining work>` replaced by one paragraph on what is left, and end
   > your turn. If the move card is declined, stop and wait.
   > continuationPrompt: "<arrival text>"

   Arrival text for every thread:
   "You moved from <this Mac> to <target>. If an earlier message told you
   your move was not accepted, a relaunched copy owns this work: end your
   turn and do nothing. Files that live outside your worktree stayed
   behind: hook records such as `~/.claude/merge-approvals`, scratchpads,
   background shells and claims on the sessions board. Re-check any of
   them before you rely on it. Provider ids differ per Mac, so run
   `agy-route --provider-id` again before a Gemini launch."
   Then, for a **go** thread: "Then: <remaining work>". For an **idle**
   thread: "You were idle; stay idle." For a **queued** thread: "You are
   queued. End your turn now and do nothing until a message that starts
   with `move-out: go` arrives. Then: <remaining work>".

   Never put an approval line (`merge #N`, `release #N`) in any message.
5. **Tell the user.** One line per thread with its link, then: "Accept N
   move cards. I relaunch any card you have not accepted in 10 minutes,
   or now when you say done." Schedule a backstop: `schedule_task` with
   `schedule: {type: "once"}` 10 minutes out, bound to this thread, prompt
   `move-out: fallback check`. Keep its id.
6. **Fallback.** On "done", the backstop, or 10 minutes, first disable the
   backstop (`schedule_task` with its `scheduledTaskId`, `enabled: false`).
   Then read each sent thread (`t3_thread_read`, `view: "activity"`). A
   thread whose newest `handoff_request` item still has
   `status: "waiting"`, or that never made one, gets a relaunch:
   1. Send it, `mode: "auto"`: "move-out: your move was not accepted.
      Commit your work and push it to your feature branch; on a protected
      branch, push to a new `move-out/<slug>` branch instead. Reply with a
      handoff note (goal, state, next step, branch, PR) with no approval
      line in it, and stop." Wait for that turn with `t3_thread_wait`.
   2. Find the same repo on the target with `t3_project_list`. No match:
      leave the thread here and name it in the report.
   3. Call `t3_thread_launch` on the target with that project, the same
      title plus " (moved)", `modelSelection` with the target `instanceId`
      from step 2 and the thread's model and options, and
      `workspaceStrategy` `{type: "worktree", baseRef: "origin/<branch>",
      startFromOrigin: true}`. With no pushed branch, use
      `origin/<default branch>`. The message is the handoff note, the
      arrival text, and "First check out `<branch>` so pushes reach the
      same PR." For a **queued** thread, omit the message and keep the note
      for the dispatcher.
   Step 8 lists the pending cards the user should now decline.
7. **Start the dispatcher**, only when something is queued. Build the
   queue only from queued threads that moved (their `handoff_request` was
   accepted) or were relaunched. Call `schedule_task` with the target's
   `environmentId` and a target `projectId`, `bindToCurrentThread: false`,
   `schedule: {type: "interval", everyMs: 300000}`, `freshSession: true`,
   title `move-out dispatcher`, and the prompt below. Then call
   `schedule_task` again with the returned `scheduledTaskId` to write that
   id into the prompt.

   > move-out dispatcher, task id <id>. Cap: <cap>.
   > Started: <the go threads' ids on the target>.
   > Queue, in order: <title, thread id, and for a relaunch its handoff
   > note>.
   > Each run: count the Started threads whose status is `running`,
   > `starting` or `preparing` (`t3_thread_list` with `allProjects`; find
   > each by id, else by title). Call
   > `t3_environment_read` for this machine, save it, and run
   > `~/.claude-kit/skills/lead/scripts/capacity.sh --machine-json` on it.
   > If running < cap and `slots` > 0, start the next queue entry: send a
   > moved thread `move-out: go. Continue.`, send a relaunched idle thread
   > its handoff note. Start one entry per run. Then call `schedule_task`
   > with task id <id> to move it from Queue to Started. When the queue is
   > empty, set `enabled: false`.
8. **Move this thread last.** Report what moved, what is queued, what was
   relaunched (and which pending cards to decline), what stayed and why,
   and the dispatcher task id. Then call `t3_thread_handoff` to the target
   with "Report the move-out result again and stop" and end the turn.

## Limits

Say these plainly when they apply.

- Every native move needs the user to accept a card. The fallback covers
  only threads still on this Mac and awake to commit and push.
- This Mac must stay awake until step 8. If the lid closes first, the
  backstop and the fallback do not run.
- A relaunched thread starts from its handoff note, not its full chat.
- Cap limits the moved threads only. Threads that already ran on the target
  keep running, and capacity readings are one sample.
- Heavy checks on the target still queue through `verify-lane` there.
- Moving back is not covered. Run this skill again on the target to move
  threads the other way.
