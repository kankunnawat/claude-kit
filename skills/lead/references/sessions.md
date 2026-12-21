# Sessions on this Mac

True for every area. Read before the first launch or send.

## Sessions

- Start: `scripts/cos-launch.sh --repo <area checkout or lane worktree>`,
  which runs `~/.t3/bin/t3 thread start` from that folder, so the session
  lands in the area's t3 project. Every start passes `--provider`,
  `--model` and `--option` for effort: Claude Opus 5.6, effort xhigh for a
  review and medium for a lane (other providers: high), unless
  `--provider`, `--model` or `--effort` name others (the provider an area's
  roster row names, or the second provider for a lane the owner routed
  there).
- The script reads the machine budget first and refuses a start with no
  room. Pass this machine's flags from the roster after `--`.
- Thread ids carry the `mcp:` prefix in `t3 thread show` and
  `t3_thread_organize`.
- Send: `~/.t3/bin/t3 thread send <id> - < <file>`. Read the reply
  ("Sent." or "Queued."). A busy thread gets it as its next turn; nothing
  is interrupted.
- Workers on this machine report with one `t3 thread send`, in the fixed format the brief
  gives, to the area's inbox thread when its manual names one, otherwise to
  the lead's thread.
- Reuse a lane's thread for a fix round only when state lives in its
  worktree, and then with a fresh context.

## Another machine

The t3 CLI starts and sends only on this machine. The t3 tools reach every
linked machine.

- The roster's Machines table says, per machine: `T3 environment`, the id
  the t3 tools take (empty: start nothing there); `Takes`, the sessions it
  may run (`all`, or a list such as `reviewers, scouts`; empty: none);
  `Lacks`, the repos and tools it does not have.
- Pick the machine by budget, as the lead skill's step 2 says. Read the
  other machine right before each start. Its reading is one CPU sample,
  and `capacity.sh` refuses a reading older than 10 minutes.
- Start, step 1: `scripts/cos-launch.sh ... --on <machine> --machine-json
  <file> -- <that machine's flags, plus --quiet-hours and the area's flags
  as for this machine>`. It checks the brief and the budget and prints
  `launch=`. It records nothing.
- Step 2: call `t3_thread_launch` with those fields, the brief text as
  `message`, `environmentId` from the roster and `projectId` from
  `t3_project_list` on that machine. Never use `delegate_task` there. On
  a linked machine it runs in the owner's own checkout. When the launch
  fails or its reply is lost, call it once more with the same
  `clientRequestId`, as the tool asks, so a lost start is not doubled.
  Never take a thread as this session's by its title: another thread can
  have the same one. When that call fails too, log the failure with its
  `clientRequestId` and start nothing more for it this wake. The next
  start of that work runs step 1 again and calls with the old
  `clientRequestId`.
- Step 3: run the step 1 command again with `--started <threadId>`, the
  thread id the launch returned. It opens the ledger row and writes the
  log line with the machine and thread id. List the machine and thread id
  in the area file's CURRENT STATE until the report is recorded, so the
  area's next lead finds the session from any machine.
- The session always gets a new worktree there, from the `--worktree` sha
  or origin's default branch, so it never touches the owner's own
  checkout. The script refuses an implement start whose brief does not
  name its sha, and a sha that origin does not have. `claudeWork` sessions
  stay here.
- It reports in its final reply. `notifyOnCompletion` wakes this thread
  once when its first run ends, best effort. The tick's Verify step reads
  the sessions this lead runs on that machine at every wake. After a lost
  wake, the report waits for this lead's next wake, such as an owner
  message, a relayed answer or another worker's report. Read the whole
  final reply with `t3_thread_read`, its `environmentId` and thread id.
  When the area's manual names an inbox, send that report there with
  `t3 thread send`. A lead that takes over finds the machine and thread
  id in CURRENT STATE.
- Keep on this machine: a merge agent or merge lane, work whose captures
  the lead reads from its local folder, and work under another account.
  For brief paths and report files, see the note under "Lines every brief
  carries" in [briefs.md](briefs.md).
- List and settle its thread on that machine with the t3 tools and its
  `environmentId`.

## Guard traps

- A Bash call whose text has "push" or "merge" inside a heredoc is blocked.
  Put the text in a file and send the file.
- Shell redirects into home paths are blocked. Write files with the Write
  tool or python.
- `git restore`, `git checkout -- <file>`, `reset --hard`, `branch -D` and
  `rm -rf` are blocked. A lane that must drop local changes stops and
  reports.
- A pipe hides a failed command's exit code. Read the code of the command
  that matters, unpiped.
