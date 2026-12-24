---
name: verify
description: "Check a change to claude-kit by installing it into a throwaway home and using the changed skill or script for real. Use before shipping any change to a skill, a script, install.sh or cloud-setup.sh, but not for README or docs alone."
---

Work in a separate worktree or a cloud session, from the repo root.
Two rules keep a test away from your real setup and live accounts:

- **Temporary home.** Set it in the same command as the run, because variables do not last from one command to the next:
  `tmp=$(mktemp -d) && mkdir -p "$tmp"/.claude/skills "$tmp"/.codex/skills "$tmp"/.agents/skills && env -u CLAUDE_CONFIG_DIR HOME="$tmp" bash install.sh`
  Without those folders `install.sh` installs nothing and still exits 0.
- **Nothing live.** Read a script or skill before you run it. Some call `gh`, `t3` or Telegram directly, by full path or through MCP, so a fake on `PATH` is not always enough.
  Use its dry run or its own tests with a fake network. If it could still reach something live, do not run it, and say so.

1. Run the two quick checks: `bash test-install.sh` and `python3 test-portability.py`.
2. Run the tests that sit next to what you changed, for example `skills/<name>/test*` or `skills/<name>/scripts/test*`.
   Run `shellcheck -S warning` on each shell script you changed. In a cloud session, install it first with `apt-get update && apt-get install -y shellcheck`.
3. Use the change:
   - A script: run it on made-up files in the temporary home. Try missing arguments, an empty input and the same call twice.
   - A skill: copy it into `.claude/skills/` of a throwaway repo with a local bare remote.
     Run `claude -p "<request>" --setting-sources project --strict-mcp-config --no-chrome --no-session-persistence --output-format stream-json --verbose` there, once with a request the skill should catch and once with one it should not. The output shows whether the skill loaded.
     This run refuses writes and most commands, so follow the skill's steps yourself in the throwaway repo to check that they do what the text says. Never loosen its permissions, because it runs in your real home.
     The first flag loads the changed copy instead of your installed one, and also turns off your own hooks. The second and third keep MCP and browser tools out.
     If `claude -p` cannot sign in, say that this check did not run.
   - `install.sh`: run it twice in the same temporary home. The second run must leave the same links.
   - `cloud-setup.sh`: do the same, with the same `env -u CLAUDE_CONFIG_DIR HOME="$tmp"`, and only in a cloud session or a container, because it installs system packages for real.
4. Say what you ran and what it showed.
   If something did not run, give the error.
