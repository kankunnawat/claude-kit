# Brief templates

Fill every `<blank>`. Keep every fixed line. One brief per session.
Pass an owner approval as recorded (who, which head, which route); never say it covers a check.
A brief is self-contained: the session knows nothing else.

## Lines every brief carries

```
You work for the <area> lead. Do the work yourself; no subagents.
No PR comments, no tracker calls (the connector may not load in a new
session; the task text is below).
Machine rule: <the area manual's machine rule, or none>. Check `uptime`
before any test run and wait if the 1-minute load is <max load: the
manual's limit, or this machine's core count> or more.
Run lint, test suites, browser checks and full proofs through
`verify-lane -- <command>`.
Check `df -g /` shows at least <min free> GiB free before anything that writes a lot.
Stage files by explicit path only. Never force-push. Delete with trash.
<the area's worker rules, word for word from its manual or the repo's rule
file>

Task (the owner's words or the tracker text, word for word): <key or short
name>, "<title>". "<body>"

End with exactly one message, then stop:
~/.t3/bin/t3 thread send <the area's inbox thread id, or the lead's thread
id> "<fixed report line>"
```

On another machine (`cos-launch.sh --on`), replace the "End with exactly one
message" line and the `t3 thread send` command after it with
`End with the report line as your final reply, then stop.` From there,
`t3 thread send` cannot reach this machine. The script refuses a brief
without that exact line, and one that still holds a send command. Local
paths mean nothing there
either. Paste a local file the session must read into the brief, and have it
put a report file's content in its final reply, above the report line. The lead
saves that content to the record folder. The "Machine rule" line uses that
machine's core count.

The Lane and Integration lane briefs are for batch mode only. A watch lead
uses Scout, Worker, Reviewer, Reviewer (round 2+, delta), Fix round and PR
Steward. The Merge agent brief stands alone: it carries none of the lines
above.

## Scout (read-only pre-screen)

```
You are a read-only scout. No edits, commits, pushes or claims. No installs,
tests, builds or browser. Read with rg, git and gh only. Fetch the trunk and
say which sha you read.

Goal: <what the owner asked for>. Pre-screen <n> items so the lead can
start at most <m> workers.

For each ticket, with file:line evidence:
1. Still true on the trunk today? Already fixed or touched by a commit or an
   open PR?
2. The smallest correct fix and where it lives. Files, rough size, generated
   files it changes, gate baselines that move.
3. The proof it needs, and whether that proof can run under the machine rule
   now.
4. Risk and reviewer tier. Does it need the owner's review flag?
5. Conflicts with work in flight: <lane branches and their files>.
<ticket-specific questions>

End with a lane split: which tickets to run now, in what order, and what
each lane must not touch.

Report file: <record folder>/prescreen-<name>.md, verdict table at the top.
Report line: "Pre-screen <name> done: <path>. <key> <verdict, one line>. ...
Lanes: <split>."
```

## Worker (watch mode: opens the PR)

```
Worker <name> for <the item in plain words>. Branch named as the repo's
rules say, cut from the trunk at <full sha>, in your own worktree.

Read first: the repo's rule file and its PR gate, from the remote default
branch.

Done when: <what a user or caller can observe>.
Scope: <files or packages>. Not in scope: <list>.

Method: test first: show the new test red, then green. One logical change
per commit, subject 72 characters or fewer.

Proof at your head: <the checks the repo's gate names>, `git diff --check`.
Say what you did not run and why.

Visible change: capture <routes, states, viewports, languages> into
<local folder>/artifacts/<name>/ before you report, and list anything odd
you see in them.
A defect you can see and name is not a known gap: fix it before you
report, or report not done.

Push the branch, no force. Open the PR the way the repo's close-out says,
against <base branch>. Never merge. Never arm auto-merge.
Report line: "<name>: PR <url>, head <full sha>. Done-when <met | not met>.
Red to green <lines>. Checks <summary>. Captures <n files, odd: list or
none>. Deviations <list or none>."
```

## Lane (batch only)

```
Lane <name> for <key> (<plain words>). Branch <type>/<area>/<key>-<slug>,
cut from the trunk at <full sha>, in your own worktree. No PR: push the
branch only.

Read first: <shared lane rules file>, then the scout report <path>,
section <key>.

Done when: <what a user or caller can observe>.
Scope: <files or packages>. Not in scope: <list>.
Must not touch: <files held by other lanes>.

Method: <the area's start step from its manual, if any> Test first:
show the new test red, then green. One logical change per commit, subject 72
characters or fewer.

Generated files: commit source only. If a bundle, compiled stylesheet or
lockfile must change, regenerate it locally for your own proof, leave it
modified and uncommitted, and write the regenerate command in your state
file. Never stage, stash or restore it.

Proof at your head: <named test files, one at a time>, <light gates>,
`git diff --check`. Say what you did not run and why.

UI change: capture <routes, states, viewports, languages> into
<record folder>/artifacts/<name>/ before you report, and list anything odd
you see in them.

State file: <record folder>/<name>.md with CURRENT STATE, red and green
lines, head, checks, and an "Integration lane runbook" section (regenerate
commands, checks that must be green after, capture list).

Push the branch, no force.
Report line: "<name>: ready, head <full sha>. Done-when <met | not met>.
Red to green <lines>. Checks <summary>. Captures <n files, odd: list or
none>. Deviations <list or none>."
```

## Reviewer (one-shot, fresh)

Run the repo's tier tool before the first reviewer starts (lead step 5).
One brief per review the tier asks for, and at least one per head.

```
You are a one-shot independent reviewer. You did not write this change.
Review only: no edits, commits, pushes, PR comments, labels or tracker
writes. No installs, tests, builds or browser.

Read first: <shared review rules file>, <tier checklist file>, the
worker's report or state file <path> (claims to verify, not trust).

Goal and done-when: <copied from the worker's brief>.
Tier: <the tier the repo's tier tool gave>. This review: <which of the
tier's reviews this one is>.
Range: <trunk full sha> .. <head full sha> on <branch>. <n> commits,
<n> files.
Known and expected, not a finding: <for example, generated pair not
committed by rule>.

Review discipline:
- Skip draft PRs by default (report `skipped: draft` unless this brief
  explicitly asks to review a draft).
- Report a recurring pattern once with representative locations instead of
  listing every instance.
- Focus on real bugs, regressions, security holes and broken invariants;
  skip cosmetic nits and pre-existing issues on untouched lines.

Check, with commands and output quoted:
1. Scope: every changed file belongs to the done-when.
2. The change itself: <specific risks from the scout report>.
3. Tests assert what a user or caller observes; each new case would fail on
   the trunk; no assertion weakened or deleted.
4. Captures, if any: read each one against the done-when.
5. Light gates, each alone, exit code read unpiped: <list>.
6. Commits: subjects, no trailers, <project commit rules>.
7. Does it need the owner's review flag?

Report file: <record folder>/review-<name>.md, first line
`VERDICT: PASS|CONCERN|BLOCK at <short sha>`, then findings with file:line
marked MUST or SHOULD, what you verified, what you could not verify, and,
in batch mode, a list for the integration lane.
Report line: "review-<name>: <VERDICT> at <short sha>. Done-when <met | not
met>. <one line per finding or none>. Flag <agree | disagree>. Report
<path>"
```

## Reviewer (round 2+, delta)

Use this brief for every fix-round re-review and for conditional-approval
verification. Always start a fresh session that did not write the original
change or the fix commits.

The repo's gate guide wins over this brief. **Full-range variant:** where the
gate requires a full-diff review at every head, replace both
`<prev_reviewed_head> .. <new_head>` ranges below with `<base> .. <new_head>`,
keep the open findings list, and drop the scope guard's last line, so the
reviewer audits every hunk. A delta-only verdict never stands in for that
review.

```
You are a one-shot fresh delta reviewer. You did not write the original
change or the fix commits. Review only: no edits, commits, pushes, PR
comments, labels or tracker writes. No installs, tests, builds or browser.

Read first: <shared review rules file>, round 1 review <path> (or the
owner's recorded conditional approval), fix-round report <path> (claims to
verify, not trust).

Inspect ONLY this delta: <prev_reviewed_head> .. <new_head> on <branch>.
Open findings or conditions to verify:
1. <finding or condition, file:line>
2. ...

Scope guard:
- Inspect ONLY <prev_reviewed_head> .. <new_head> against the listed open
  findings or conditions above.
- Verify the fix commits introduce no new bugs, regressions, security holes
  or out-of-scope changes.
- Do NOT reopen closed findings from round 1 and do NOT audit untouched
  hunks for new nits.

Check, with commands and output quoted:
1. Each listed finding or condition: resolved, wrong, or still open at
   <new_head>, with observable test proof.
2. New risk or extra scope in <prev_reviewed_head> .. <new_head>: none, or
   list each issue with file:line.
3. Light gates, each alone, exit code read unpiped: <list>.
4. Commits in the delta: subjects, no trailers, <project commit rules>.

Report file: <record folder>/review-<name>-delta.md, first line
`VERDICT: PASS|CONCERN|BLOCK at <short sha>`, then per-item status
(`resolved | wrong | still open`), any new delta findings marked MUST or
SHOULD, and what you verified.
Report line: "review-<name>-delta: <VERDICT> at <short sha>. Items
resolved <a>, wrong <b>, still open <c>. New delta risk <none | list>.
Report <path>"
```

## PR Steward

Use this brief to keep approved or open PRs mergeable while trunk is green.
A PR Steward never reviews, approves or merges.

```
You are the PR Steward for <area> (<repo>). Keep these open or approved PRs
mergeable: <list of #N and branches>. Work in isolated worktrees. Never
rebase, never force-push.

First step (mandatory): check remote <default branch> CI health
(`python3 <path-to-merge-agent>/merge-agent.py doctor --repo <repo>`, or
read-only checks of the push-triggered CI on origin/<default branch> tip).
If <default branch> CI is red (`default_branch_ci` names a failing check): PAUSE all branch
refreshes across every listed PR immediately (whatever base it targets),
make no commits or pushes, and report red trunk back to the lead so one
trunk-repair worker fixes trunk before any branch refreshes resume.

Only when <default branch> CI is green, for each listed PR:
1. Read live PR state first, including its actual `baseRefName`; skip
   drafts, closed/merged PRs, and PRs with hold/flag labels.
2. Check CI health on `origin/<baseRefName>` (reusing the <default branch>
   check when `baseRefName` matches <default branch>, or running read-only
   checks on `origin/<baseRefName>` tip when the PR targets a non-default
   base such as a stacked PR parent or release branch). If
   `origin/<baseRefName>` CI is red, pause refreshing that PR and report
   the red base branch back to the lead.
3. Allowed maintenance only: merge ONLY `origin/<baseRefName>` (the PR's
   declared base branch — NEVER merge <default branch> into a stacked PR
   or release-targeted PR whose `baseRefName` differs) into behind
   branches, retrigger stale or flaky CI runs, and fix trivial merge
   conflicts or test breakages directly caused by the base merge.
4. Keep fixes strictly scoped to mergeability; never expand feature scope
   or change product behavior. Escalate non-trivial conflicts or failures
   back to the lead for a normal fix round.

Hard prohibitions:
- NEVER merge <default branch> into a PR whose `baseRefName` is a different branch.
- NEVER post review verdicts.
- NEVER approve a PR.
- NEVER merge a PR or arm auto-merge.

Proof at each updated head: targeted checks for touched files, `git diff
--check`. Push updated branches without force.
Report line: "steward <name>: trunk <green | red at <short sha>> (other
bases <green | red list, or none>). Updated <PRs and heads, or none>.
Retriggered <PRs, or none>. Escalated <PRs with reason, or none>."
```

## Merge agent (only under a standing approval, lead step 7)

```
You are the merge agent for <repo>, started by the <area> lead under this
standing approval, quoted from the area's manual: "<the approval line,
word for word>" (<its date>), in <area file path>, under "<heading>".
Read the line there first. If it is not there, report that and stop.
Act inside its exact scope and no further.

Run /merge-agent as written, in this checkout. This brief names no PR to
merge and gives no merge instruction; the skill, the repo's gate guide
and the merge guard decide each PR.

End with exactly one message, then stop:
~/.t3/bin/t3 thread send <the area's inbox thread id, or the lead's thread
id> "merge-agent <repo>: <one line per PR, as the skill reports it>"
```

## Fix round

```
Fix round <1 | 2> of 2 for <key>, worker <name>. Fresh context, the
worker's own worktree, branch <branch>, pushed head <full sha>.

Read first: <the rules the first brief named>, the state file if there is
one, the review <path>.
State you inherit: <files modified and uncommitted on purpose, and why>.

Fix exactly these, each test-first in its own commit:
1. <finding, file:line, the observable test>
2. ...
Not in this round: <list, and who handles each>.

Proof, captures (recapture only what changed, names ending
`__after-fix<n>`), state file update, push: as in the first brief.
Report line: "<name> fix <n>: head <full sha>. <finding> <done | not done>
... Red to green <lines>. Checks <summary>. Deviations <list or none>."
```

## Integration lane (batch only)

```
Integration lane for <date>. Build branch <daily branch> from the fresh
trunk and open the single daily PR after <time>.

Inputs: <lane branch, head, state file, review file> for each lane.

Steps:
1. Put each lane's source commits on the daily branch. Drop lane commits
   that only carry generated files.
2. Reword subjects over 72 characters.
3. Regenerate every generated pair once, in one commit, with the commands
   from each lane's runbook. Re-run each lane's tests that depend on them.
4. Run the heavy proof under the machine rule: <typecheck, wide tests,
   off-machine runs>.
5. Take the captures the lane runbooks list, from the daily branch.
6. Own any gate baseline change, with the measured number.
7. PR text: what changed per ticket, proof, Deviations (copy each review's
   list), UI captures at the top. Flag it for owner review if any review
   said so.
Never merge. Never arm auto-merge.
Report line: "integration <date>: PR <url>, head <full sha>. Lanes in
<list>, held <list and why>. Proof <summary>. Flag <set | not needed>."
```
