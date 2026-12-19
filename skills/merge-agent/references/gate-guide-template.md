# PR gate guide template

The merge-agent skill fills this template when a repo has no PR gate guide.
Replace every `[bracket]` with a fact about this repo, or cut the line.
Paste the result as a `## PR gate` section in the file the repo's agents already read (`CLAUDE.md` or `AGENTS.md`).
Open it as a pull request. It waits for [owner], like every change to a gate.

Everything below the line is the guide.

---

## PR gate

Every pull request body carries a risk line and a reason:

```
Risk: low|medium|high
Safe because: <one sentence>
```

The author sets the tier.
The highest row that matches any file or behavior in the diff wins.
A reviewer or the merge agent who disagrees with the tier raises it, never lowers it.

| Tier | The diff has | Who reviews | Proof before merge |
|---|---|---|---|
| Low | Only docs, tests, comments or UI copy. No runtime behavior changes. | A fresh review of the full diff passes at the head commit. | CI is green on the head commit. |
| Medium | A behavior change in [main source paths] that fits no high row. | A fresh review passes at the head commit. | The low proof. The change runs the way a user would use it, with [verification skill or command]. The PR body shows that proof. |
| High | A file under [migration, deploy and CI paths]. Code that writes or deletes [customer or user] data. Sign-in, sessions, roles, tokens or secrets. [Money rules, if any.] A change to this guide. | The medium review, plus [a second independent reviewer, or the owner]. | The medium proof, run on [a copy of real data or a staging cell]. It writes nothing to a live system. |

### Fresh review

- A fresh review comes from a session or person that did not write the change.
- The reviewer gets the diff range and the head commit, not the author's conclusions.
- Report a recurring pattern once with representative locations instead of flagging every instance.
- Focus on real bugs, regressions, security holes and broken invariants; skip cosmetic nits and pre-existing issues on untouched lines.
- On round 2+, unless the tier row asks for a fresh review of the full diff, review only the delta (`<prev reviewed SHA>..<new head SHA>`) against round 1's open findings and verify the fix commits add no new risk or scope; do not reopen closed findings or hunt nits in untouched hunks.
- The review passes with 0 blocker and 0 important findings left open.
- A minor finding is fixed or listed under "Known gaps" in the PR body.
- The review names the commit it read.

### Verdict format

The verdict goes [in the PR body under "Proof", or in a PR comment that starts with `[PREFIX]:`].
It names the head commit, the tier, the reviewer and the finding counts:

```
[Verdict line, for example: Proof: PASS at <full SHA>, tier medium, reviewer <who>, 0 blocker, 0 important, 1 minor]
```

### A new commit needs a new review

The review, the proof and the merge bind to one full head SHA.
A commit after the reviewed one needs a review of the new range before merge.
Proof from an older commit is reported as carried over, with that commit.

### Base-merge carry

[Optional: cut this section if every base merge needs a fresh review.]

- A passing verdict at `<reviewed SHA>` carries across a merge of `[default branch]` into the PR branch only when `[repo gate carry tool]` verifies all of:
  - every PR-changed file is byte-identical to its state at `<reviewed SHA>`;
  - the branch has a single merge-base with `[default branch]` and no extra non-merge commits since `<reviewed SHA>`;
  - the new head's tree equals the tree of a clean `git merge-tree --write-tree <reviewed SHA> <base tip>`, so a conflict resolved by keeping the PR's side (which reverts the base's change) never carries;
  - CI is green on the new head commit.
- Never carry a verdict by hand or by `git patch-id` alone. If the tool fails or any PR file changed, run a fresh review.

### Independent gate review

[Optional: cut this section if every sensitive folder waits for [owner].]

- Non-behavioral edits in sensitive folders declared by this repo (for example `[test harnesses, lint configs, build scripts]`) may clear with an independent gate verdict (`[PREFIX]-GATE: PASS` at `<full SHA>` from a fresh reviewer that did not write the change) instead of waiting on `[owner]`.
- `CLAUDE.md`, `AGENTS.md`, `.claude/`, `.agents/`, `.github/` (at any depth) and this guide remain strictly owner-held and never clear via an independent gate verdict.

### Merge

- [Owner], [other maintainers] or an agent merges once the gate for the tier passes at the head commit.
- An agent merges only where the owner's guardrails allow it.
- Use [a merge commit, or squash]. [Say what this repo never does.]
- Pin the head: `[the repo's merge command, with --match-head-commit <full SHA>]`.
- Never use `--auto` or `--admin`. Never enable auto-merge.
- For stacked pull requests, merge from the bottom.
  After each merge, change the next pull request's base to `[default branch]` and wait for CI before you merge it.

### What always waits for the owner

A pull request that changes any of these waits for [owner]. An agent does not merge a change to its own gate.

- This guide, wherever it lives.
- `CLAUDE.md` or `AGENTS.md`, at any depth.
- Anything under `.claude/`, `.agents/` or `.github/`, at any depth.
- [Other paths this repo holds back, such as release files or schema migrations.]

A flag or hold label on a pull request stops the merge. Only [owner] adds or removes it.

### After merge

- [Steps that follow a merge here, such as a staging check, a tracker move or retargeting a stacked PR. Write "Nothing." if there are none.]
- The merge agent writes nothing to the tracker. Its landing report names the move, and [the coordinator, or the owner] makes it.
