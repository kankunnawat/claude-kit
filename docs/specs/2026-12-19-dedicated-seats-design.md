# Dedicated seats that ask the owner directly: design

Date: 2026-12-19.
Status: draft, not ready for approval.
A second review on 2026-12-19 blocked this draft too: a seat that ends its turn on a question stops all its other work until Kan answers, and reports sent by T3 itself or by the Hausback inbox skip the pending check.
The notifier repair (design item 4) drew no blocking finding in either review.
Kan asked for it on 2026-12-19 ("check BX first, then write the spec").
A first review on 2026-12-19 blocked the first draft; this draft is narrower (see "What the review changed").

Home:

- claude-kit: `skills/cos/SKILL.md`, `skills/lead/SKILL.md`, `skills/lead/references/briefs.md`, `skills/lead/references/sessions.md`, `skills/merge-agent/SKILL.md`, `skills/unblock-all/SKILL.md`, `skills/unblock-all/references/owner-contract.md`, `skills/finish/SKILL.md`.
- dotfiles: `bin/.local/bin/t3-wait-watch.sh` and `tests/t3-wait-watch-test.sh`.
- kan-brain: `cos/roster.md`.

It changes two rules of the [attention limits design of 2026-11-27](2026-11-27-cos-attention-limits-design.md): a lead exists only while its area is busy, and a lead's decision reaches Kan through the chief of staff thread.
The two limits of that design stay: three open asks per area and three active areas.

## Goal

When a session needs a decision from Kan, he gets a message on his phone, and he answers the session that asked.
Each area has a fixed thread for its lead and one for its merge agent.
The same setup works in every area: Hausback first, then agentic discovery, then the setup repos.

## What exists today (grounding)

Every number below was read on BX (BXTHMPLT034) on 2026-12-19, unless a line names the MacBook.

**The roles.**

- One chief of staff session holds every area (`cos` skill).
  The roster names its thread on the MacBook since 2026-12-18.
- A lead runs one area (`lead` skill).
  The roster names three lead threads, all on BX: hausback (batch), alphaos (on hold, watch) and agentic-discovery (watch).
  The workflow area (dotfiles and claude-kit) and hausback-suite are on hold since 2026-12-16; content-studio has no lead.
- A merge agent is a session the lead starts or asks for, and settles after its report (`lead/SKILL.md:184-190`).
- Hausback also has its own named seats with one handoff file each (`owner-pane:hb-agent`), and a board for owner asks (`owner-pane:owner-do-next`).
- No release manager exists in any skill.

**How an ask reaches Kan today.**

- A lead reports an ask to the chief of staff thread.
  The chief of staff asks it at once only when Kan's newest message there is under 15 minutes old (`cos/SKILL.md:132-141`).
  Otherwise it waits for a report, at 08:00 or 23:30 Bangkok.
- The chief of staff relays each answer to the lead (`cos/SKILL.md:212-214`).
  The chief of staff is on the MacBook and the leads are on BX.
  This is the layout that made two answers wait 29 h 03 min in November.
- A lead writes an ask as plain text in two named cases: "start the merge agent in <repo>" (`lead/SKILL.md:136-141`) and any ask in night mode (`lead/SKILL.md:95-98`).
- A lead can also ask with the question tool, and does: the "hausback lead" thread asked 2 questions that way in three days.

**The notifier that already runs.**

- `t3-wait-watch.sh` runs on BX every 60 seconds under launchd.
  It sends Kan a Telegram message when a thread waits on a question or a tool approval.
  It uses no model, and it has no night or hour check.
- It sent a message for every wait it saw: 40 waits in three days (3, 15 and 22), 40 messages.
- 29 of the 40 were tool approvals in three worker threads (12, 12 and 5).
  11 were questions: 6 in a merge agent thread, 3 in a Telegram check thread, 2 in the lead thread.
  All 40 were in hausback-core.
- It reads 10 of the 22 open threads on BX.
  It reads the roster's repos and `~/.t3/projects`.
  The `t3` CLI has no command that lists projects, so a project outside those two sources is never read.
  It misses 8 threads in the scratch project (the chief of staff's own BX thread is one of them) and 1 in Lung Lek.
  The 3 Bitazza threads are also unread, and must stay unread.
- It cannot see an ask written as plain text.
- The message names the thread id as text; it carries no link.
- On 2026-12-19 it logged 13 "thread list timed out after 60s" errors while the Mac was at full load.
  A wait is carried over a failed read, not lost.
  Nobody is told that the watcher is blind.
- It is not known whether the MacBook runs this job.

**What this evidence does and does not show.**

Kan's report is that sessions need his input and he is not told.
The log shows the notifier told him of every wait it could see.
So the gap is one or more of these, and the data cannot say which:

1. The Telegram messages do not reach him, or 29 tool approvals bury the 11 questions.
2. The ask was in a thread the notifier does not read (12 of 22).
3. The ask was plain text, or it waited in the chief of staff's queue for a report.

Question 1 below settles the first.
The design repairs the second and the third.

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
Each seat asks its decisions in its own thread with the question tool.
The notifier on that Mac messages Kan.
He answers in that thread from T3 on his phone.
No relay, and nothing crosses Macs.

## Design

### 1. A seat

A seat is one role in one area: lead, or merge agent.
It has a fixed thread title (`<area> lead`, `<area> merge`) and a roster entry.
The thread can be replaced when its context fills; the title and the entry stay.
A replacement thread is a new start, so it needs Kan's yes as today (`cos/SKILL.md:91`).

- **Lead seat.** An active area's lead stays when it is idle.
  The rule "an idle lead stands down on the owner's yes" (`lead/SKILL.md:243-251`) and the report line that asks for it go away.
  A watch lead has no timer, so an idle seat uses no machine time.
  A lead stands down only on Kan's word.
  The hold rules do not change: a held lead gives status only.
- **Merge seat.** One thread per area that the lead hands PRs to.
  The lead no longer settles it after each report (`lead/SKILL.md:184-190`).
  Its grant does not change: the `merge-agent` skill, the repo's gate guide, the merge guard, and Hausback's merge lane rules decide each run and each PR exactly as today.
  Where an area's manual holds no standing approval, the lead still asks before each run (question 3).
- **Hausback.** Its own seat names and handoff files stay.
  Its merge seat is the session that holds the merge lane (`hb-merge`).
  Its seats still file each owner action on the Hausback board.
- **One Mac per seat.** The thread, the notifier that watches it and Kan's answer are on the same Mac.
  A seat is started locally on that Mac, never over the link.
- **The roster.** The `Lead thread` column stays, because `cos`, `lead`, `unblock-all`, `finish` and the notifier's test read it.
  A new `Seats` table lists every other seat: area, role, thread, machine, since.
- **Never settled.** The never-settle lists in `unblock-all/SKILL.md:270-273`, `finish/SKILL.md:235-239` and `lead/SKILL.md:184-190` gain "a thread the roster's Seats table names".

### 2. A seat asks its decisions itself

- A seat that needs a decision from Kan ends its turn with the question tool: one ask per call, the recommended option first.
  The notifier sees it and messages Kan.
  This replaces the plain-text "start the merge agent in <repo>" ask.
- Kan answers in that thread.
  His answer to a seat's own question is not a question or pushback from him, so it sets no hold on the area (owner contract, hold rule).
- **Approvals are not decisions.** Nothing about them changes.
  The merge approval question keeps its fixed text and options and goes alone.
  A typed `merge #N` or `release #N`, the Hausback rule-file case, and the verified chief of staff approval stay where and how they are today.
- **A report must not answer a question.** Workers, reviewers, the merge seat and the area inbox send their reports with a bare `t3 thread send` today (`briefs.md:26-28` and `198-201`, `sessions.md:21-23`).
  A send into a thread with an open question is taken as its answer (owner contract, "A send can answer a pending question").
  So every send into a seat's thread runs that contract's pending check first.
  When the seat waits on a question, the sender skips the send and ends with its report as its final reply.
  The seat's first step after Kan answers is to read the final replies of the threads it started, as the lead's tick already does.
- A worker still reports to its lead; only seats ask Kan.
- **Night mode is unchanged:** no question and no ping; the ask is listed and stated in the last message.
  When night mode ends, the morning report's flag pass tells each seat to ask its listed asks with the question tool.
  That send also runs the pending check.
- The limit of three open asks per area stays, and the lead still lists them in its state file.

### 3. The chief of staff stops asking for the seats

- It keeps the roster, the queue page, the two reports, the settle sweep, the retro, and its own asks about the roster.
- For an ask a seat holds open as a question, it lists the ask and links the thread.
  It does not ask it again and does not relay an answer.
  This changes `cos/SKILL.md:132-145` (ask at once, old asks) and `212-214` (relay), and the ask mode of `unblock-all` (`SKILL.md:42-47`).
- No agent answers a seat's question for Kan with `t3_pending_request`; `unblock-all/SKILL.md:150-155` says so for merge questions today and extends to every seat question.
- When Kan answers a seat's ask in the chief of staff thread anyway, it replies with the link to the seat's thread.
- An area with no seat keeps today's path.
- Its reports add one line when a T3 project on a Mac is not in that Mac's watch list (item 4).

### 4. Repair the notifier

Edits to `t3-wait-watch.sh` only.
The launchd job is not unloaded or replaced.

- **Watch list.** A file on each Mac lists extra T3 project ids to read.
  On BX it gets the scratch project and Lung Lek.
  A project is read only when it is listed, so Bitazza projects stay out.
- **Blind alert.** When one project has failed to read for 15 minutes, send one message that names it, and one when it is back.
- **Questions first.** In one message, question waits are listed before tool approvals.
- **Both Macs.** Install the same job on the MacBook with the existing `scripts/install-t3-wait-watch.sh`.
  It covers the chief of staff's own asks and the reviewers and scouts that run there.

### 5. Order across areas

1. Hausback: its lead and merge lane threads exist; name them as seats.
2. Agentic discovery: its lead exists; its merge seat starts at its next PR.
3. Setup (dotfiles, claude-kit; kan-brain added to the same row): on hold today.
   Resuming it needs Kan's word to the chief of staff, and one other area on hold while four would be active.
4. AlphaOS, hausback-suite and content-studio get seats when Kan resumes them or gives them a lead.

## Questions for Kan

1. **Do the Telegram messages from Atlas ("t3 thread waiting on you") reach you in time to act?**
   This one has no recommendation; it is a fact only you know.
   Yes: the missing asks are in the unread threads and the relay, which this design repairs.
   No: the delivery is fixed first, and the rest waits.
2. **Where do you answer a seat's decision: in the seat's own thread, or still in the chief of staff thread?**
   Recommended: the seat's own thread.
   The answer needs no relay and never crosses Macs.
   The other choice keeps one thread for everything, with the wait for a report and the relay that fail today.
3. **Give agentic discovery's manual a standing approval, so its lead wakes the merge seat without asking you each time?**
   Recommended: yes.
   It is the existing rule in the lead skill; the PR gate and the merge guard still decide every PR.
   Without it you get one "start the merge agent" question per run.
   Hausback is not part of this question; its merge lane grant stays as it is.
4. **Build Duet or Grok Bot copies of the seats now?**
   Recommended: no, not in this change.
   They cannot see T3 threads or approve, and the Grok Bot push is broken.
   Look again after the seats have run a week.
5. **The release manager: in this change, or its own spec?**
   Recommended: its own spec, after the seats run.
   A release differs in each repo (Hausback promotions stay with Loong's lane or you; AlphaOS has its own release steps), so it needs each repo's release guide read first.
   It becomes a third role in the Seats table.

## Order of work

After approval, as a plan in `docs/plans/`:

1. Check the MacBook: is the notifier installed, are its dotfiles current.
2. Notifier: watch list, blind alert and question order, with tests in `tests/t3-wait-watch-test.sh`; install on the MacBook.
3. Skills: the seat rules in `lead` (with `briefs.md` and `sessions.md`), `merge-agent`, `cos`, `unblock-all`, `finish` and the owner contract.
4. Roster: the `Seats` table and the Hausback rows, through the chief of staff.
5. Run Hausback on it for a week, then agentic discovery.

Each repo change is a PR with a fresh review, as the guardrails say.

## Risks

| Risk | Answer |
|---|---|
| A report is taken as the answer to a seat's question | Every send into a seat's thread runs the pending check; a skipped report stays in the sender's final reply. |
| A seat with an open question cannot take reports | It reads them right after Kan answers. Three open asks per area cap how long that lasts. |
| Tool approvals from workers keep most of the messages (29 of 40) | Not reduced here. Questions are listed first in each message; fewer approvals is a later change. |
| An ask is written as plain text anyway | The morning and evening flag pass still reads last messages, as today. |
| A seat thread grows stale or full | The handoff in the lead skill already moves the role to a new thread, on Kan's yes. |
| Two sessions take one seat | The `/lead` table already refuses a second live lead; the merge seat gets the same check. |
| Kan answers in two places | The chief of staff lists and links a seat's ask; it does not ask it. |

## What the review changed

The first draft was blocked by a fresh review on 2026-12-19.
This draft takes these out or corrects them:

- The merge seat's grant "for the life of the thread": removed, because it changed who may merge.
- A new quiet-hours rule and a new stand-down rule on hold: removed; both stay as today.
- "A `Seats` table replaces the `Lead thread` column": the column stays.
- "The lead skill tells a lead to ask in plain text": true only for two named cases.
- Approvals moved to the question tool "as they are": approvals do not move at all.
- Added: the pending check on reports, the never-settle entries, the named lines in `cos` and `unblock-all`.

## Not yet specified

- A link in the Telegram message that opens the thread on the phone.
  No T3 address that opens from Telegram was checked.
- Fewer tool approval pings from workers.
- Whether the notifier should also read last messages for plain-text asks.
  One reading of 10 open threads on 2026-12-19 found none.
- What a held area's merge seat does.
- A lead for kan-brain: the chief of staff commits there and stops on commits it did not make.
- How a release manager seat prepares a release in each repo.
- What a Duet or Grok Bot front door would do, if question 4 is reopened.

## Out of scope

- The verified chief of staff approval refuses today: the hook pins the old BX thread, and the roster's holder is a MacBook thread.
  It is an existing defect with its own fix.
- Fixing the Grok Bot push hook that fails with HTTP 400 on BX.
- Adding the T3 tools to Claude Code sessions outside T3, and T3 Connect.
  Both store or expose a T3 login.
- Bitazza projects and the work brain's roster.
- Any change to who may merge, release or deploy.
