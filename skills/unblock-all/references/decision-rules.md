# Decision rules

Shared by `unblock-here` (this thread) and `unblock-all` (every thread).
A rule both need lives here, once.
Any session that decides or escalates for the user follows these rules,
whether or not it runs either skill.
The user's own dated decisions live in the standing-decision index their
rules name, not here.

## Triage each ask

Put every ask in exactly one bucket:

1. **Already answered.** Search the project's standing-decision index and
   decision records, the session's progress record, and the user's earlier
   answers in this conversation. If one covers the ask, answer the thread and
   cite the source. Do not ask the user again.
   An ask the chief of staff record lists as open is already with the user.
   When you are not the chief of staff, do not ask it again: tell the thread
   the chief of staff has it. The one exception is a pass over one area
   that the user runs ("Scope" in `unblock-all`).
2. **Yours to decide.** Reversible, inside work the user already approved, and
   not reserved to the user: retry order, which of two equivalent approaches,
   running a capture or a re-check, queueing, closing a to-do whose target is
   gone, opening a feature branch and a PR for approved work where the
   user's rules let agents open PRs (it stops at the open PR), closing a
   ticket, task or row whose work merged or that a later item replaced,
   when a written standing approval allows it and this session owns that
   tracker write (see "Authority", and "Tracker writes after a merge" under
   "Who owns what", in [the owner contract](owner-contract.md); never
   closing a PR or deleting data).
   If no session owns the close, list it for the user.
   If another session owns it, tell the area's lead.
   If you are that lead or the area has none, list it for the user instead.
   Decide, tell the thread, and list the call in one line of the user
   reply.
3. **The user's decision.** Product scope, architecture, anything written to an
   external tracker or posted under the user's name
   (except what bucket 2 allows), messages to other people,
   merges (except what bucket 5 lists),
   production deploys and live writes, spending (prices, quotes,
   purchases), deleting data, force-pushes, closing a PR, pushes to a
   protected branch, real customer data, a command that restarts, stops or
   reconfigures running sessions or the app that hosts them, and anything
   the thread's own rules reserve for the user.
4. **Someone else must act.** Draft the message for the user to send (a
   paste-by-hand file, per the user's rules) instead of asking a question.
5. **Action for the user.** Hands-on work only the user can do (a review,
   a click in an external UI, a setting only they can change), a merge whose
   merging session runs on another machine (see "Asking the owner to land a
   PR" in [the owner contract](owner-contract.md)), or an ask whose repo
   rules, a question already waiting in that thread, or a source this skill
   cannot send to require the user to go there.
   List it with the exact place to go; it is not a question.
   For an other-machine merge with no question open there, tell the merging
   session to open one only as that section allows.
   Do not put an ask here when a click or a word in the thread the user is
   in is enough, except for those other-machine merges.
   A secret a thread needs is in this bucket: the user enters it on that
   machine, in the thread's own secret form or in a file they write
   themselves, never in a message.
6. **Not ready to ask.** The ask rests on a claim nobody has measured or
   checked. Send it back to its thread for the measurement. It reaches the
   user only with the evidence attached. A review of a change the user can
   see, with no screenshots attached, is in this bucket: it goes back for
   the captures.
   An action that sends the user to a page or a login is also in this
   bucket until its thread has opened that page with that login and says
   what the user will see there. When no login of the user's works there,
   the thread asks for the yes it needs to run the check itself.

Read an earlier approval for its exact scope. A design-only approval covers
a proposal for the user to see, not the build.

Check live state before you keep an ask; an old message is not evidence:

- Search the tracker before asking to file something. It may already exist.
- Check each PR's state and mergeability. For a conflict, list the files
  (`git merge-tree --write-tree --name-only origin/<base> <head>`). A
  conflict in a docs file only changes the ask.
- A "review PR X" to-do is stale once X is merged or closed. A "decide a
  follow-up" to-do is not: it stays live while its item is open.
- A closed, unmerged PR may have a replacement. Look for one before you call
  its to-do stale.

Merge asks that share one root cause. Drop asks made stale by later events
(PR merged, slot freed, item closed).

## Present one batch

Ask in the thread the user is in whenever a click or a word is enough.
For merges, follow "Asking the owner to land a PR" in
[the owner contract](owner-contract.md). Never ask locally when the merging
session runs on another machine. Send the user to another thread only for
hands-on work, an other-machine merge, or where the repo's own rules or a
question already waiting there require it.

Ask with `AskUserQuestion`: one question per decision, at most 4 per call.
With more than 4, ask the 4 that unblock the most, then the rest after the
answers come back.
A same-machine merge that the merge guard lets the user approve by a click
uses the exact one-click form (`merge <repo>#<N> at <full head>?`, options
`Approve merge #<N>` and `Not now`, with no "(Recommended)" marker), alone
in its call.

Keep every question and option short. The user reads them on a phone.

- **Question:** at most two sentences and about 40 words. First what is
  blocked, with plain words next to every PR or ticket number. Then the
  question. It stands on its own: the dialog may hide your earlier text.
- **Header chip:** `D1 <topic>`, one or two words.
- **Options:** 2 to 4. Label of 1 to 4 words, not counting the marker; the
  recommended one first, ending in "(Recommended)". Description of one
  sentence: the fact that decides it, or its main cost.
- **Outward writes:** an option that approves an outward write (a tracker
  write, a comment, a state change, a merge, a message to someone, spending)
  adds a second sentence starting "Approves:". Picking it is that approval,
  for that action, target and scope only.
- **Deletes:** Before you offer a delete, check that the delete guard lets
  an agent run it. If it does not, say in the option that the owner must do
  it by hand.
- **Cut:** background the user already knows, a restated question, hedging,
  internal file names, and any option nobody would pick.
- **Plain words:** as "Reaching the owner" in
  [the owner contract](owner-contract.md) says. A question asked again
  that way is still unanswered, so it is not a re-ask.
- Bundle many stale-looking old asks into one question ("close all as
  stale" or "review one by one").
- Questions from an earlier pass that are still unanswered come first,
  marked "still open", with their age. Drop one only when live state made it
  stale.
- Order by how much work an answer unblocks, then by how cheap it is to
  answer.
- Never re-ask what the user declined or already answered.
- Never use letters from a non-Latin script in labels.
- Never send the user to another thread, a PR, a doc or a board to answer
  when a click or a word here is enough, except for a merge whose merging
  session runs on another machine ("Asking the owner to land a PR" in
  [the owner contract](owner-contract.md)). Link one only for hands-on
  work, eyes on an artifact or a UI, an other-machine merge, or where the
  repo's own rules or a question already waiting there require it.
- Without `AskUserQuestion`, send one text reply: number the decisions D1,
  D2 and the options 1, 2, 3, so "D1 2, D2 1" cannot be misread.

The reply around the questions is at most about 8 lines: a count line, the
actions for the user, "decided by me" one-liners, and what waits on other
people. No per-thread narration.

## Log the answer

Log each decision once, in the area's decision record:

- the record the area's manual names, the way its "Unblock pass" section
  says, when it has one;
- otherwise the Log of the area's file (`cos/areas/<area>.md`) in the brain
  that lists the area;
- for an area with no file, the chief of staff's record of the day
  (`cos/records/<date>.md`) in the brain that lists the area;
- for an item in no area, that record in the brain your rules name. A
  personal item never goes to the work brain, and a work item never
  leaves it.

Search the record first: the lead or the chief of staff may have logged
the decision already. "Once" is per record: a session's own progress
record (step 5 of `unblock-all`) is separate, and when it is the same file
the one line is enough.
Unless the manual names its own tool, append with
[`cos-log.py`](../../lead/scripts/cos-log.py) `<record> <text-file>`.
It appends at the end of the file, where the Log section is. The line
names the thread, the question in a few words, the
answer, and who decided: the user, in their words, the standing
decision you cited, or this session, under bucket 2.
A rule written from a decision quotes the owner's words; ask about anything the owner did not say, and do not add it.

When `cos-log.py` exits 3, the line matched a pattern in the record's banned list.
First check that the item belongs in this record and brain.
If it does not, log the decision in the right record and brain.
If both are right, reword the line only if the match is a name you can drop.
Otherwise, leave the line out and name it in your reply as not logged.
Never edit the banned list.
When it exits 2 with "record not found", leave the record alone and name
the line in your reply as not logged, so the session that keeps the
record can add it.
