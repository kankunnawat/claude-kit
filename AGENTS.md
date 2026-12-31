# Claude Kit

## PR gate

These tiers apply to pull requests targeting `main`.
In the PR body, write `Risk: low`, `Risk: medium` or `Risk: high` and explain why under `Safe because:`.
Use the highest tier that matches the full diff.
Reviewers may raise the tier.

| Tier | Change | Required proof |
|---|---|---|
| Low | Docs, comments or tests that change neither agent behavior nor CI requirements | The CI job `check` passes. |
| Medium | Skill instructions, scripts or other behavior outside the high tier | Low proof plus a run of the changed workflow. Record the input and observed result in the PR. |
| High | Installation, cloud setup, CI, review or merge rules, credentials, or writes to user data | Medium proof in a disposable checkout with fixtures. Use a temporary home for installation. Kan also reviews the change. |

Run `./test-install.sh` before pushing changes to `install.sh`.
Use fixtures for external writes and never test against live accounts.

### Independent verdict

Every tier requires a passing independent review at the current head.
Give an independent reviewer the base-to-head diff range and full head SHA.
The reviewer must read the full diff and must not have written the change.
Follow Kan's current reviewer requirements, including fresh Claude Opus review for Astra changes.
The opener records the verdict under Proof in the PR body.
When the merge agent obtains a fresh review, it records that verdict in a PR comment.

```text
Proof: PASS at <full SHA>, tier <tier>, reviewer <name>, 0 blocker, 0 important, <count> minor
```

Use FAIL for any unresolved blocker or important finding.
Fix minor findings or list them under Known gaps.
A failed review stops the merge.
Every new head needs fresh review and proof.
Identify any older evidence by commit.

### Landing on main

Only Kan merges high-risk PRs, even when the path check misses a behavior change.
Kan holds `install.sh`, `cloud-setup.sh`, `skills/merge-agent/` and `skills/land-pr/`.
Kan also holds `skills/finish/`, `skills/unblock-all/references/owner-contract.md`, `test-install.sh` and `test-portability.py`.
Treat all held paths as high risk.
Agents must use a PR for every high-risk or held change.
For other changes, follow Kan's current direct-push rules.
Only Kan merges changes to this guide or files matching `CLAUDE*.md` or `AGENTS*.md` at any depth.
The same rule holds files under `.claude/`, `.claude-plugin/`, `.agents/` or `.github/` at any depth.
A hold or flag label stops the merge until Kan removes it.

An agent may merge Kan's other PRs only when Kan's guardrails and the merge guard allow it.
Confirm the PR targets `main` and the review and checks pass at the same full head SHA.
Use a merge commit.

```sh
gh pr merge <N> --merge --match-head-commit <full SHA>
```

Never use auto-merge, admin overrides or force pushes.
Confirm GitHub shows the PR merged into `main`.
For a stack, merge the bottom PR first.
Retarget the next PR to `main` and verify the new diff, review and CI before merging.
Leave tracker updates to the owner.
