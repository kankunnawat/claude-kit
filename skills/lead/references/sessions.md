# Sessions on this Mac

True for every area. Read before the first launch or send.

## Sessions

- Start: `scripts/cos-launch.sh --repo <area checkout or lane worktree>`,
  which runs `~/.t3/bin/t3 thread start` from that folder, so the session
  lands in the area's t3 project. Every start passes `--provider`,
  `--model` and `--option` for effort: Claude Opus 5.5, effort xhigh, unless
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
- Workers report with one `t3 thread send`, in the fixed format the brief
  gives, to the area's inbox thread when its manual names one, otherwise to
  the lead's thread.
- Reuse a lane's thread for a fix round only when state lives in its
  worktree, and then with a fresh context.

## Another machine

The t3 CLI starts and sends only on this machine. The t3 tools reach every
linked machine.

- Pick the machine by budget, as the lead skill's step 2 says. Read the
  other machine right before each start: its reading is one CPU sample.
- Start: `scripts/cos-launch.sh ... --on <machine> --machine-json <file>`
  `-- <that machine's roster flags>`. It checks the brief and the budget,
  opens the ledger row, writes the log line and prints `delegate=`. Then
  call `delegate_task` with those fields, the brief text as `task`,
  `target.environmentId` from the roster and `target.projectId` from
  `t3_project_list` on that machine. A start that `delegate_task`
  refuses gets a log line that says so.
- The session always gets a new worktree there, so it never touches the
  owner's own checkout. The brief names the full sha to start from; the
  script refuses a sha that origin does not have.
- It reports in its final reply, which `delegate_task` returns to this
  thread. Its brief ends with `End with the report line as your final
  reply, then stop.` in place of the `t3 thread send` lines.
- Keep a session on this machine when the other one lacks its repo, a tool
  its proof needs, or current guard hooks (the roster's Machines notes list
  what each machine lacks), and for a merge agent or merge lane, work
  whose captures the lead reads from its local folder, and work under
  another account. Brief paths and report files: see the note under
  "Lines every brief carries" in [briefs.md](briefs.md).
- List and settle its thread on that machine: the t3 tools take its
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
