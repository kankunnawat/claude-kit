---
name: verify
description: "Check a change to claude-kit by installing it into a throwaway home and using the changed skill or script for real. Use before shipping any change to a skill, a script, install.sh or cloud-setup.sh, but not for README or docs alone."
---

Run everything from the repo root.
Never install into your real home.
Install into a temporary one, in a single command, because variables do not last from one command to the next:
`tmp=$(mktemp -d); mkdir -p "$tmp"/.claude/skills "$tmp"/.codex/skills "$tmp"/.agents/skills; env -u CLAUDE_CONFIG_DIR HOME="$tmp" bash install.sh`
Without those folders `install.sh` installs nothing and still exits 0.

1. Run the two quick checks: `bash test-install.sh` and `python3 test-portability.py`.
2. Run the tests that sit next to what you changed, for example `skills/<name>/test*` or `skills/<name>/scripts/test*`.
   Run `shellcheck -S warning` on each shell script you changed. In a cloud session, install it first with `apt-get install -y shellcheck`.
3. Use the change:
   - A script: run it against fixtures in a temporary folder. Try missing arguments, an empty input and the same call twice.
     If it calls an outside tool, fake that tool first, under a temporary `HOME` when the script calls it by full path.
   - A skill: copy it into `.claude/skills/` of a throwaway repo. Start fresh sessions there with `claude -p "<request>" --setting-sources project --strict-mcp-config`, one request the skill should catch and one it should not, and check that it does what the text says.
     Without the first flag your installed copy of the skill loads, not the changed one. That flag also turns off your own hooks. The second flag keeps live MCP tools out.
     So first put a fake version of every outside tool the skill calls (`gh`, `t3`, senders) on `PATH` and use a local bare git remote. A fake on `PATH` does not catch a tool called by its full path, such as `~/.t3/bin/t3`. If you cannot fake a tool, do not run the skill, and say so.
     If `claude -p` cannot sign in, say that this check did not run.
   - `install.sh`: run it twice in a temporary home. The second run must leave the same links.
   - `cloud-setup.sh`: run it twice with a temporary home, and only in a cloud session or a container, because it installs system packages for real.
4. Say what you ran and what it showed.
   If something did not run, give the error.
