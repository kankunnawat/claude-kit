---
name: verify
description: "Check a change to claude-kit by installing it into a throwaway home and using the changed skill or script for real. Use before shipping any change to a skill, a script, install.sh or cloud-setup.sh, but not for README or docs alone."
---

Run everything from the repo root.
Never install into your real home and never use live accounts.

1. Run the two quick checks: `bash test-install.sh` and `python3 test-portability.py`.
2. Run the tests that sit next to what you changed, for example `skills/<name>/test*` or `skills/<name>/scripts/test*`.
   Run `shellcheck -S warning` on each shell script you changed.
3. Use the change:
   - A script: run it against fixtures in a temporary folder. Try missing arguments, an empty input and the same call twice.
   - A skill: install into a temporary home, then give a fresh session a request the skill should catch and one it should not. Check that it does what the text says.
   - `install.sh`: run it twice in a temporary home. The second run must change nothing.
   - `cloud-setup.sh`: run it only in a cloud session or a container, because it installs system packages.
4. Say what you ran and what it showed.
   If something did not run, give the error.
