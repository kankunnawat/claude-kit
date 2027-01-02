# claude-kit

Kan's personal skills for Claude Code and Codex. These are the workflow verbs
that follow me between machines and repositories, so they live here instead of
in a dotfiles repo: `ship`, `park`, `pickup`, `finish`, `worktrees`,
`review-plan`, and friends.

Several of them extend [superpowers](https://github.com/obra/superpowers)
rather than replace it. `ship` drives the superpowers chain end to end;
`park` and `pickup` add the handoff that chain needs when a session runs out
of context halfway through. If you use superpowers, these sit on top of it. If
you don't, most of them still stand alone.

## What's in it

| Skill | What it does |
|---|---|
| `ship` | Runs an approved spec end to end: `superpowers:writing-plans` → `review-plan` → `superpowers:subagent-driven-development` → review. Stops at the PR boundary. |
| `park` | Freezes an in-flight chain to disk before you clear context. Not the built-in `/rewind`. |
| `pickup` | Resumes from that state, including work parked in a git worktree. |
| `review-plan` | Adversarial rubric pass over a plan or spec. Finds the gaps before execution does. |
| `finish` | Runs the repository's declared close-out ritual: commit, push, and whatever its `Close-out:` line specifies. |
| `merge-agent` | Makes the session a repo's merge agent: finds the PR gate guide the repo declares and follows it to review, verify and merge your open PRs, or drafts a guide as a PR when there is none. |
| `land-pr` | Takes one open PR of yours to merge-ready: a fresh review, fixes for what it confirms, one review of the fixes and proof by risk tier, then merges where your guardrails let an agent merge. Follows the repo's PR gate guide when it has one. |
| `cos` | Makes the session the chief of staff over every area you work in: it keeps the roster, runs your one queue, relays your answers to the area leads and reports twice a day. It never implements, reviews, merges or starts workers. |
| `lead` | Makes the session one area's lead: it starts workers and fresh reviewers as separate sessions within the machine budget and brings open PRs to merge-ready. A batch area's lead also picks up tickets. It never implements or merges. |
| `night-mode` | Keeps agents working overnight while heavy checks wait for a cool Mac and run one at a time, so the fans stay low. Needs the `night-mode` and `verify-lane` commands from the dotfiles repo. |
| `move-out` | Before you leave a Mac, asks every working t3 thread to move itself to another linked Mac (usually BX). The target's load decides how many run at once; the rest wait and a dispatcher on the target starts them as room frees. Relaunches any thread whose move card is still pending after 10 minutes. |
| `whats-next` | Read-only position check against the repository's tracker. Answers where you are without starting work. |
| `worktrees` | Where worktrees live, how they get created, and when they get cleaned up. |
| `rendering-specs-as-html` | Keeps every spec and plan as a synced `.md` + `.html` pair. |
| `no-ai-slop` | Edits or audits a draft for AI writing patterns without flattening the voice. |
| `define-goal` | Defines measurable completion goals for Claude Code and Codex. |
| `pick-driver` | Decides who drives a task: interactive turns, a `/goal`, or a `/loop` prompt file. Drafts the goal line or loop file when one wins. |
| `semantic-computer-use` | Drives native macOS apps through the accessibility tree instead of pixel clicking. |
| `build-landing` | Phased method for a marketing landing page: context, guideline, three directions, browser prototype, linted plan, build, verify, deliver, lessons. Scripts for contrast, plan lint, browser verification, and Vercel delivery. |
| `build-landing-auto` | Adds 50%, 75%, and 100% review presets to `build-landing`. Keeps its artifacts, quality gates, and delivery authority. |
| `unblock-all` | Sweeps every t3code thread (was `unblock-decisions`), or one area's with `/unblock-all <area>` or when you run it in that area's lead, through the t3 MCP tools or the `t3` CLI, plus Claude Code remote sessions, Cowork and Duet where a tool reads them (the rest it names as not covered): finds each session that needs you, answers what standing decisions cover, then files the rest as to-dos (`flag` mode, run at each chief of staff report, where the list is your one queue) or asks them one by one with a recommendation (`ask` mode), relays the answers and settles finished threads. |
| `unblock-here` | The same pass for the current thread only: asks that thread's open decisions in the thread, each with a recommendation, and acts on the answers. |

`quiz` is parked in `skills-disabled/` (0 uses in 60 days); `install.sh` links only `skills/`.

`blast-radius`, `reflect`, and `sharpen` come from pstack (`~/.agents/pstack`), not from this kit.

Skill names installed by `install.sh` are unprefixed, so a skill can refer to
another by bare name across machines.
When installed as the `kan-kit` Claude plugin, every skill carries the `kan-kit:` prefix
(for example `kan-kit:ship`), and bare-name calls between skills are not verified in
a plugin-only install.

## Install

```bash
git clone https://github.com/kankunnawat/claude-kit ~/.claude-kit
~/.claude-kit/install.sh
```

Each skill is symlinked as a whole directory into `~/.claude/skills`,
`~/.codex/skills`, and `~/.agents/skills`. Whichever directory does not exist
is skipped, so a machine with only one agent needs no flags. Rerun the script
after a `git pull`; it is idempotent.

`CLAUDE_CONFIG_DIR` is honoured if you run Claude Code under a non-default
config directory. Pass `--copy` instead of symlinking, for containers where
the clone path is temporary.

## Claude apps

The kit is also a Claude plugin, for the `/` menu in the Claude apps.
Add it once to your claude.ai account:

1. Open [claude.ai/customize/plugins](https://claude.ai/customize/plugins).
2. Select **Add > Add marketplace** and enter `kankunnawat/claude-kit`.
3. Add the `kan-kit` plugin. A plugin name can't start with `claude-`, which is reserved.
4. Turn on **Sync automatically** for the marketplace, so changes on `main` arrive without another step.

The skills then have a prefix, such as `/kan-kit:ship`.
The manifests set no version, so every commit on `main` counts as an update.

Claude Code downloads account plugins too.
On a machine that already has the kit from `install.sh`, each skill then shows twice.
Turn the plugin copy off there:

```bash
claude plugin disable kan-kit@synced
```

## Cloud sessions

Two setup scripts, depending on how much you want.

**Skills only.** Paste this into the environment's setup script field, for
Claude Code on the web or for Codex cloud:

```bash
#!/bin/bash
mkdir -p ~/.claude/skills
git clone --depth 1 https://github.com/kankunnawat/claude-kit ~/.claude-kit \
  && ~/.claude-kit/install.sh
true
```

For a Codex cloud environment, substitute `~/.codex/skills` in the `mkdir`.

**Skills, superpowers, rules, and CLI tools.** `cloud-setup.sh` is the same
script for both clouds. It creates the agent homes, installs the skills,
installs [superpowers](https://github.com/obra/superpowers), writes `CLOUD.md`
as `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` if those do not already
exist, and installs `rg`, `fd`, and `ast-grep`:

```bash
#!/bin/bash
git clone --depth 1 https://github.com/kankunnawat/claude-kit ~/.claude-kit \
  && ~/.claude-kit/cloud-setup.sh
true
```

Every step is non-fatal and the script always exits 0. A setup script that
exits non-zero fails the session, so an unguarded failure would stop sessions
from starting at all. Read its log lines in the provisioning output to see
which steps landed.

Superpowers goes in two ways. Claude gets the plugin, so its skills keep the
`superpowers:` prefix that a local install and the `ship` skill both expect.
Codex gets a plain clone of `obra/superpowers` symlinked into
`~/.codex/skills`, because `codex plugin add` needs a marketplace snapshot that
a fresh container does not have, and the CLI may not be on `PATH` at all when
the setup script runs. Both agents get every skill. The clone is also Claude's
fallback if the plugin install fails.

`CLOUD.md` is a portable subset of a local ruleset: response shape, workflow,
philosophy, code quality, testing, security, commits. It carries nothing
machine-specific, and a project's own CLAUDE.md or AGENTS.md overrides it.

Configure this once per environment, not once per repository.

Verified in the tested 2026-09-01 Claude Code cloud and Codex cloud profiles:
skills, rules, CLI tools, and superpowers installed successfully. Those profiles
allowed anonymous public-repository reads during setup. The known Codex profile
permits network access during setup only; do not use it during the run. Tool
presence or reachability does not grant permission. Verify another active
environment's network policy and checkout order before using its capabilities.

If the active Codex profile exposes **Post setup caching**, use **Reset cache**
after changing the setup script. A cached container does not rerun setup until
that reset in the known profile.

The tested Claude Code cloud profile cached the filesystem after its first run.
It reran setup only when the script or network configuration changed, or after
its snapshot expired in about seven days. A pushed kit change can take that long
to propagate unless the setup script changes. Verify current profile behavior
before estimating propagation.

The `mkdir` in the skills-only script is load-bearing. A setup script runs as
root before the agent launches, so the skills directory does not exist yet,
and `install.sh` skips a target directory that is missing. Without it the
script installs nothing and still reports success. `cloud-setup.sh` does its
own `mkdir`, which is why its setup script is one line shorter.

## Contributing

Skills are plain Markdown: `skills/<name>/SKILL.md` plus any supporting files.
Open a pull request. Run `./test-install.sh` before pushing if you touched
`install.sh`.
