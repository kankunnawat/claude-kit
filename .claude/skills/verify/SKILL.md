---
name: verify
description: "Check a change to claude-kit by installing it into a throwaway home and using the changed skill or script for real. Use before shipping any change to a skill, a script, install.sh or cloud-setup.sh, but not for README or docs alone."
---

Run everything from the repo root.
Never install into your real home.
For a temporary home, unset `CLAUDE_CONFIG_DIR`, set `HOME` to a new folder and create `.claude/skills`, `.codex/skills` and `.agents/skills` in it. Without those folders `install.sh` installs nothing and still exits 0.

1. Run the two quick checks: `bash test-install.sh` and `python3 test-portability.py`.
2. Run the tests that sit next to what you changed, for example `skills/<name>/test*` or `skills/<name>/scripts/test*`.
   Run `shellcheck -S warning` on each shell script you changed. In a cloud session, install it first with `apt-get install -y shellcheck`.
3. Use the change:
   - A script: run it against fixtures in a temporary folder. Try missing arguments, an empty input and the same call twice.
   - A skill: copy it into `.claude/skills/` of a throwaway repo. Give a fresh `claude -p` session there one request the skill should catch and one it should not, and check that it does what the text says.
     For a skill that pushes or posts, give that repo a local bare remote and put a fake `gh` first on `PATH`.
     If `claude -p` cannot sign in, say that this check did not run.
   - `install.sh`: run it twice in a temporary home. The second run must leave the same links.
   - `cloud-setup.sh`: run it twice with a temporary home, and only in a cloud session or a container, because it installs system packages for real.
4. Say what you ran and what it showed.
   If something did not run, give the error.
