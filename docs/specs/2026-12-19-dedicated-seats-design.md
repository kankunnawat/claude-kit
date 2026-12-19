# Dedicated seats that ask the owner directly: design

Date: 2026-12-19.
Status: draft, waiting for Kan's approval.
Kan asked for it on 2026-12-19 ("check BX first, then write the spec").
Home: `skills/cos/`, `skills/lead/`, `skills/merge-agent/` and `skills/unblock-all/references/owner-contract.md` in this repo, `bin/.local/bin/t3-wait-watch.sh` in dotfiles, and `cos/roster.md` in kan-brain.
It changes two rules of the [attention limits design of 2026-11-27](2026-11-27-cos-attention-limits-design.md): a lead exists only while its area is busy, and every ask reaches Kan through the chief of staff's one queue.
The two limits of that design stay: three open asks per area and three active areas.

## Goal

When a session needs Kan, he hears within about a minute, on his phone, and he answers the session that asked.
Each area has a fixed place to talk to, for its lead and for its merge agent.
The same setup works in every area: Hausback first, then agentic discovery, then the setup repos.

## What exists today (grounding)

Every number below was read on BX (BXTHMPLT034) on 2026-12-19, unless a line names the MacBook.

**The roles.**

- One chief of staff session holds every area (`cos` skill).
  The roster names its thread on the MacBook since 2026-12-18.
- A lead runs one area (`lead` skill).
  The roster names three lead threads, all on BX: hausback, alphaos and agentic-discovery.
  A fourth, workflow (dotfiles and claude-kit), is on hold since 2026-12-16.
- A merge agent is started when a PR is ready (`merge-agent` skill).
  With no standing approval the lead asks Kan "start the merge agent in <repo>" each time.
- No release manager exists in any skill.

**How an ask reaches Kan today.**

- A lead keeps no ask list of its own.
  It writes the ask in the last message of its thread, and the ask reaches Kan through `unblock-all` in flag mode.
- The chief of staff runs flag mode at its two reports, 08:00 and 23:30 Bangkok.
  Between reports it asks at once only when Kan's newest message in the chief of staff thread is under 15 minutes old.
- So an ask raised at 09:00 can wait until 23:30, unless Kan happens to be in the chief of staff thread.
- The chief of staff then relays the answer to the lead.
  The chief of staff is on the MacBook and the leads are on BX.
  This is the layout that made two answers wait 29 h 03 min in November.

**The notifier that already runs.**

- `t3-wait-watch.sh` runs on BX every 60 seconds under launchd.
  It sends Kan a Telegram message when a thread waits on a question or an approval.
  It uses no model.
- It works for what it can see: 40 waits in three days (3, 15 and 22), and 40 messages sent.
  29 were tool approvals and 11 were questions.
  All 40 were in hausback-core.
- It cannot see an ask typed as plain text.
  Such a thread shows `completed` with no pending request.
  The lead skill tells a lead to ask exactly that way.
- It covers 10 of the 22 open threads on BX.
  It reads the roster's repos and `~/.t3/projects`.
  The `t3` CLI has no command that lists projects, so a project outside those two sources is never read.
  It misses 8 threads in the scratch project (the chief of staff's own BX thread is one of them) and 1 in Lung Lek.
  The 3 Bitazza threads are also unread, and must stay unread.
- On 2026-12-19 it logged 13 "thread list timed out after 60s" errors while the Mac was at full load.
  A wait is carried over a failed read, not lost.
  Nobody is told that the watcher is blind.
- It is not known whether the MacBook runs this job.

**The assistant layer.**

- Claude Duet reaches a Mac only through Remote Control.
  Those sessions get no T3 tools and fall back to the `t3` CLI.
  On the MacBook that finds 1 of 9 open threads.
- Grok Bot uses the same CLI to read.
  Its one advantage was a push: Claude Code hooks that post to it when a session asks through a tool.
- That push has failed on BX since 2026-12-09.
  Every post got HTTP 400 (121 on 2026-12-19 alone); the last success was 2026-12-07.
  On the MacBook the hook's two secret files are absent.
- A message relayed by another agent is never Kan's word.
  So a Duet or Grok Bot copy of a seat could not approve a merge in any case.

## Shapes considered

**A. Keep the hub; make the chief of staff report more often.**
Costs nothing new.
The ask still makes two hops, and the second hop crosses Macs.

**B. A copy of each agent in Duet or Grok Bot.**
This is Kan's first idea.
The copy cannot see T3 threads, cannot approve, and its push is broken today.
It would add a second place for each role to drift.

**C. Seats that ask Kan themselves, with the notifier as the push.** (chosen)
Each seat asks in its own thread with the question tool.
The notifier on that Mac messages Kan.
He answers in that thread from T3 on his phone.
No relay, and nothing crosses Macs.

## Design

### 1. A seat

A seat is one role in one area: lead, or merge agent.
It has a fixed thread title (`<area> lead`, `<area> merge`), a row in the roster and a state file in the brain.
The thread can be replaced when its context fills; the title, the row and the file stay.

- **Lead seat.** An active area's lead stays when it is idle.
  It has no timer in watch mode, so an idle seat uses no machine time.
  The report line "idle lead: stand it down?" goes away, which is one ask fewer.
  A lead still stands down when Kan holds the area.
- **Merge seat.** It starts the first time a lead has a PR to hand over, and then stays.
  Kan types `/merge-agent` in it once; that is its grant for the life of the thread.
  A replacement thread needs that word again.
  The ask "start the merge agent in <repo>" then happens once per thread, not once per PR.
  Hausback keeps its own merge lane rules; its merge seat is the session that already holds the lane.
- **One Mac per seat.** The thread, the notifier that watches it and Kan's answer are on the same Mac.
  A seat is started locally on that Mac, never over the link.
- **The roster.** A `Seats` table replaces the `Lead thread` column: area, role, thread, machine, since.
  `merge-approval.py` reads only the Holder line, so it is not affected.

### 2. A seat asks Kan itself

- A seat that needs Kan ends its turn with the question tool: one ask per call, the recommended option first.
  The notifier sees it and messages Kan within about a minute.
- Kan answers in that thread.
  His click or his typed word there is direct, so no relay is needed and the approval rules are met as they are.
- A worker still reports to its lead; only seats ask Kan.
- Night mode and quiet hours are unchanged: no question then, the ask waits in the last message for the morning report.
- The limit of three open asks per area stays, and the lead still lists them in its state file.

### 3. The chief of staff gets smaller

- It keeps the roster, the queue page, the two reports, the settle sweep and the retro.
- It stops relaying asks and answers between Kan and the leads.
  Its queue stays a view of what the seats hold open.
- Its reports add one line when a T3 project on a Mac is not in that Mac's watch list (item 4).

### 4. Repair the notifier

Edits to `t3-wait-watch.sh` only.
The launchd job is not unloaded or replaced.

- **Watch list.** A file on each Mac lists extra T3 project ids to read.
  On BX it gets the scratch project and Lung Lek.
  A project is read only when it is listed, so Bitazza projects stay out.
- **Blind alert.** When one project has failed to read for 15 minutes, send one message that names it, and one when it is back.
- **Both Macs.** Install the same job on the MacBook with the existing `install-t3-wait-watch.sh`.

### 5. Order across areas

1. Hausback: its lead and merge threads exist; name them as seats and move asks to the question tool.
2. Agentic discovery: its lead exists; its merge seat starts at its next PR.
3. Setup (dotfiles, claude-kit, and kan-brain added to the same row): on hold today.
   Resuming it needs Kan's word to the chief of staff, and one other area on hold while four would be active.

## Questions for Kan

1. **Where do you answer an ask: in the seat's own thread, or still in the chief of staff thread?**
   Recommended: the seat's own thread.
   The Telegram message links you to it, one tap, and the answer needs no relay.
   The other choice keeps one thread for everything, with the 15-hour wait and the cross-Mac relay that fail today.
2. **Build Duet or Grok Bot copies of the seats now?**
   Recommended: no, not in this change.
   They cannot see T3 threads or approve, and the Grok Bot push is broken.
   Telegram plus T3 on the phone already reaches you.
   Look again after the seats have run a week.
3. **The release manager: in this change, or its own spec?**
   Recommended: its own spec, after the seats run.
   A release differs in each repo (Hausback promotions stay with Loong's lane or you; AlphaOS has its own release steps), so it needs each repo's release guide read first.
   The seat shape here already fits it: a third role in the same table.

## Order of work

After approval, as a plan in `docs/plans/`:

1. Check the MacBook: is the notifier installed, are its dotfiles current.
2. Notifier: watch list and blind alert, with tests in `tests/t3-wait-watch-test.sh`; install on the MacBook.
3. Skills: the seat rules in `lead`, `merge-agent`, `cos` and the owner contract.
4. Roster: the `Seats` table and the Hausback rows, through the chief of staff.
5. Run Hausback on it for a week, then agentic discovery.

Each repo change is a PR with a fresh review, as the guardrails say.

## Risks

| Risk | Answer |
|---|---|
| More Telegram messages | Three open asks per area still cap it; night mode still holds questions. |
| An ask is typed as plain text anyway | The morning and evening flag pass still reads last messages, as today. |
| A seat thread grows stale or full | The handoff in the lead skill already moves the role to a new thread; the title and row stay. |
| Two sessions take one seat | The `/lead` table already refuses a second live lead; the merge seat gets the same check. |
| Kan answers in two places | With answer 1, the chief of staff thread shows the queue and links; it no longer asks. |

## Not yet specified

- Whether the notifier should also read last messages for plain-text asks.
  One reading of 10 open threads on 2026-12-19 found none, so there is no case for it yet.
- How a release manager seat prepares a release in each repo.
- What a Duet or Grok Bot front door would do, if question 2 is reopened.
  It needs one live test of what each can reach.

## Out of scope

- Fixing the Grok Bot push hook that fails with HTTP 400 on BX.
- Adding the T3 tools to Claude Code sessions outside T3, and T3 Connect.
  Both store or expose a T3 login.
- Bitazza projects and the work brain's roster.
- Any change to who may merge, release or deploy.
