#!/usr/bin/env python3
"""Offline tests for merge-agent.py. No network: only the pure parts run."""

import base64
import importlib.util
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT = Path(__file__).resolve().parent / "merge-agent.py"
_spec = importlib.util.spec_from_file_location("merge_agent", SCRIPT)
ma = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ma)

HEAD = "a" * 40
TRUNK = "e" * 40


def facts(**overrides):
    base = {
        "state": "OPEN",
        "author": "me",
        "author_is_you": True,
        "head": HEAD,
        "head_matches_reviewed": True,
        "is_draft": False,
        "mergeable": "MERGEABLE",
        "checks_on_head": {"pass": 3, "fail": 0, "pending": 0, "total": 3, "ran": True},
        "held_files": [],
        "labels": [],
    }
    base.update(overrides)
    return base


class KitGateTest(unittest.TestCase):
    def test_kit_guide_holds_installers_and_merge_rules(self):
        guide = SCRIPT.parents[2] / "AGENTS.md"
        hits = ma.find_gate_headings(guide.read_text(), guide.name)
        patterns = ma.held_patterns(hits, lambda path: None)
        held = [
            "install.sh",
            "cloud-setup.sh",
            "test-install.sh",
            "test-portability.py",
            "skills/merge-agent/merge-agent.py",
            "skills/land-pr/SKILL.md",
            "skills/finish/SKILL.md",
            "skills/unblock-all/references/owner-contract.md",
            "AGENTS.md",
            ".github/workflows/ci.yml",
        ]
        paths = held + ["skills/whats-next/SKILL.md"]
        self.assertEqual(ma.held_files(paths, ma.gate_files(hits), patterns), sorted(held))


class GateHeadingTest(unittest.TestCase):
    def headings(self, text):
        return [hit["heading"] for hit in ma.find_gate_headings(text, "CLAUDE.md")]

    def test_finds_each_gate_heading(self):
        text = "\n".join([
            "# Repo",
            "## PR gate",
            "### Fresh review",
            "### Integration and close-out",
            "## Merge",
            "## Close-out",
            "## Setup",
        ])
        self.assertEqual(
            self.headings(text),
            ["PR gate", "Fresh review", "Integration and close-out", "Merge", "Close-out"],
        )

    def test_reports_file_and_line(self):
        hits = ma.find_gate_headings("intro\n\n## pr GATE\n", "AGENTS.md")
        self.assertEqual(hits, [{"file": "AGENTS.md", "heading": "pr GATE", "line": 3, "points_to": [], "held_patterns": [], "list_refs": []}])

    def test_close_out_bullet_takes_its_continuation_lines(self):
        text = "\n".join([
            "- Close-out: branch, PR, review.",
            "  Agents land PRs with `.agents/skills/land/SKILL.md`; a general merge skill hands over to it.",
            "- Review: read `docs/review.md`.",
            "  More review text in `docs/more.md`.",
        ])
        hits = ma.find_gate_headings(text, "CLAUDE.md")
        self.assertEqual(hits[0]["points_to"], [".agents/skills/land/SKILL.md"])

    def test_files_a_gate_section_points_at_are_gate_files(self):
        text = (
            "## Setup\n"
            "See `docs/setup.md`.\n"
            "### Integration and close-out\n"
            "PR work: `docs/guides/merge-lane.md`; promotion: [branching](docs/guides/branching.md).\n"
            "## Notes\n"
            "Read `docs/notes.md`.\n"
            "- Close-out: follow `docs/close.md`."
        )
        files = ma.gate_files(ma.find_gate_headings(text, "AGENTS.md"))
        self.assertEqual(files, ["AGENTS.md", "docs/close.md", "docs/guides/branching.md", "docs/guides/merge-lane.md"])

    def test_close_out_line_plain_and_bulleted(self):
        text = "Close-out: commit and push.\n- Close-out: branch, PR, review.\n* **Close-out:** merge.\n"
        hits = ma.find_gate_headings(text, "CLAUDE.md")
        self.assertEqual([hit["line"] for hit in hits], [1, 2, 3])
        self.assertTrue(all(hit["heading"] == "Close-out:" for hit in hits))

    def test_ignores_unrelated_headings_and_code_fences(self):
        text = "## Checks\n## Data\n```bash\n# merge the branch\nClose-out: fake\n```\n## Emerge\n"
        self.assertEqual(self.headings(text), [])

    def test_review_rules_hint_only_without_a_heading(self):
        text = "Every change needs a review before you merge it."
        self.assertTrue(ma.review_rules_hint([text], []))
        self.assertFalse(ma.review_rules_hint([text], [{"file": "CLAUDE.md", "heading": "Merge", "line": 1}]))
        self.assertFalse(ma.review_rules_hint(["Run the tests."], []))

    def test_imports_resolve_relative_and_skip_home_paths(self):
        text = "@AGENTS.md\n@~/.claude/x.md\n@/abs/y.md\n@../outside.md\nsee @inline.md\n"
        self.assertEqual(ma.find_imports(text, "CLAUDE.md"), ["AGENTS.md"])
        self.assertEqual(ma.find_imports("@rules.md\n", "docs/CLAUDE.md"), ["docs/rules.md"])


class HeldPatternTest(unittest.TestCase):
    CLOSE_OUT = (
        "- Close-out: PR, review, merge.\n"
        "  The approval covers a PR that changes no `db/migrations/**` file, nothing under `docs/runbooks/` or `.superpowers`,\n"
        "  and no path in the \"infra and gates\" list of `rules/routing.md` section 1.\n"
        "  Run `pnpm test` from `apps/`.\n"
        "## Setup\n"
        "Nothing under `tmp/` is held here."
    )

    def test_hold_lines_in_the_gate_section_give_patterns_and_list_refs(self):
        hit = ma.find_gate_headings(self.CLOSE_OUT, "CLAUDE.md")[0]
        self.assertEqual(hit["held_patterns"], [".superpowers", "db/migrations/**", "docs/runbooks/"])
        self.assertEqual(hit["list_refs"], [["infra and gates", "rules/routing.md"]])
        self.assertIn("rules/routing.md", hit["points_to"])

    def test_named_list_patterns_come_only_from_lines_that_name_the_list(self):
        text = (
            "T2 patterns, data: `src/server/**`.\n"
            "T2 patterns, Infra and Gates: `.github/**`, `scripts/**`, `**/package.json`, `vercel.json`, `/slash-command`."
        )
        self.assertEqual(ma.list_patterns(text, "infra and gates"), ["**/package.json", ".github/**", "scripts/**", "vercel.json"])

    def test_resolved_patterns_read_each_listed_file_once(self):
        hits = ma.find_gate_headings(self.CLOSE_OUT, "CLAUDE.md")
        reads = []

        def read(path):
            reads.append(path)
            return "infra and gates: `scripts/**`"

        patterns = ma.held_patterns(hits, read)
        self.assertEqual(patterns, [".superpowers", "db/migrations/**", "docs/runbooks/", "scripts/**"])
        self.assertEqual(reads, ["rules/routing.md"])

    def test_patterns_hold_matching_paths(self):
        patterns = ["scripts/**", "docs/runbooks/", "**/package.json", "**/tsconfig*.json", "vercel.json", ".superpowers"]
        for path in (
            "scripts/gates/ci-scope.test.ts",
            "docs/runbooks/self-hosted-runner.md",
            "Docs/Runbooks/A.md",
            "package.json",
            "apps/web/package.json",
            "tsconfig.base.json",
            "apps/web/tsconfig.json",
            "vercel.json",
            ".superpowers/notes.md",
        ):
            self.assertTrue(ma.is_held_file(path, (), patterns), path)
        for path in ("scriptsx/a.ts", "src/scripts/a.ts", "vercel.json.bak", "docs/runbook.md", "apps/web/package.jsonc"):
            self.assertFalse(ma.is_held_file(path, (), patterns), path)


class HandOverTest(unittest.TestCase):
    def test_a_line_that_hands_merging_to_a_repo_skill(self):
        text = (
            "- Close-out: PR, review.\n"
            "  Agents use the `land` skill (`.agents/skills/land/SKILL.md`); a general merge skill hands over to it.\n"
            "Release with `.agents/skills/release/SKILL.md`.\n"
            "```\n"
            "a general merge skill hands over to `.claude/skills/fake/SKILL.md`\n"
            "```"
        )
        found = ma.find_hand_over(text, "CLAUDE.md")
        self.assertEqual([(hit["file"], hit["line"], hit["skill"]) for hit in found], [("CLAUDE.md", 2, ".agents/skills/land")])


class HeldFileTest(unittest.TestCase):
    def test_instruction_and_config_files_are_held(self):
        for path in (
            "CLAUDE.md",
            "AGENTS.md",
            "pkg/CLAUDE.local.md",
            "apps/web/AGENTS.override.md",
            ".claude/settings.json",
            ".agents/skills/x/SKILL.md",
            ".github/workflows/ci.yml",
            "docs/.github/x",
            "a/b/.claude/c/d.txt",
            "claude.md",
            "pkg/agents.md",
            ".GitHub/workflows/ci.yml",
            ".claude",
            "pkg/.github",
        ):
            self.assertTrue(ma.is_held_file(path), path)

    def test_ordinary_files_are_not_held(self):
        for path in ("src/claude.ts", "README.md", "docs/the-agents.md", "github/ci.yml", "src/.githubrc"):
            self.assertFalse(ma.is_held_file(path), path)

    def test_gate_guide_file_is_held(self):
        self.assertFalse(ma.is_held_file("docs/guides/merge.md"))
        self.assertTrue(ma.is_held_file("docs/guides/merge.md", ["docs/guides/merge.md"]))
        self.assertTrue(ma.is_held_file("Docs/Guides/Merge.md", ["docs/guides/merge.md"]))

    def test_held_files_filters_and_sorts(self):
        paths = ["src/a.py", ".github/ci.yml", "CLAUDE.md", "src/a.py"]
        self.assertEqual(ma.held_files(paths), [".github/ci.yml", "CLAUDE.md"])

    def test_wildcard_directory_holds_direct_and_nested_files(self):
        held = ["apps/web/migrations/a.sql", "apps/web/migrations/old/b.sql"]
        other = [
            "apps/web/migrations-old/a.sql",
            "apps/web/sub/migrations/a.sql",
            "apps/migrations/a.sql",
        ]
        for pattern in ("apps/*/migrations/**", "apps/*/migrations/"):
            with self.subTest(pattern=pattern):
                self.assertEqual(ma.held_files(held + other, patterns=[pattern]), held)
                self.assertTrue(ma.is_held_file("Apps/API/Migrations/C.sql", patterns=[pattern]))

        pattern = "**/migrations/**"
        with self.subTest(pattern=pattern):
            held = ["migrations/a.sql", "x/y/migrations/z/a.sql"]
            paths = held + ["x/migrations-old/a.sql"]
            self.assertEqual(ma.held_files(paths, patterns=[pattern]), held)

    def test_hold_labels(self):
        self.assertEqual(ma.hold_labels(["bug", "merge-lane:flagged", "On-Hold", "module:ui"]), ["merge-lane:flagged", "On-Hold"])


class ChecksTest(unittest.TestCase):
    def test_counts_check_runs_and_statuses(self):
        items = [
            {"status": "COMPLETED", "conclusion": "SUCCESS"},
            {"status": "COMPLETED", "conclusion": "SKIPPED"},
            {"status": "COMPLETED", "conclusion": "FAILURE"},
            {"status": "IN_PROGRESS", "conclusion": ""},
            {"state": "SUCCESS"},
            {"state": "PENDING"},
            {"state": "ERROR"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 3, "fail": 2, "pending": 2, "total": 7})

    def test_newer_run_of_a_check_replaces_the_older_one(self):
        # PR 137: pr-gate failed, then passed twice after body edits, on the same head.
        items = [
            {"name": "pr-gate", "app": {"slug": "github-actions"}, "id": 3, "status": "completed",
             "conclusion": "success", "started_at": "2026-12-02T10:12:19Z"},
            {"name": "pr-gate", "app": {"slug": "github-actions"}, "id": 1, "status": "completed",
             "conclusion": "failure", "started_at": "2026-12-02T09:56:34Z"},
            {"name": "pr-gate", "app": {"slug": "github-actions"}, "id": 2, "status": "completed",
             "conclusion": "success", "started_at": "2026-12-02T10:04:01Z"},
            {"name": "check", "app": {"slug": "github-actions"}, "id": 4, "status": "completed",
             "conclusion": "success", "started_at": "2026-12-02T09:56:34Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 2, "fail": 0, "pending": 0, "total": 2})

    def test_newer_failure_still_fails(self):
        items = [
            {"name": "pr-gate", "workflowName": "pr-gate", "status": "COMPLETED", "conclusion": "SUCCESS",
             "startedAt": "2026-12-02T09:00:00Z"},
            {"name": "pr-gate", "workflowName": "pr-gate", "status": "COMPLETED", "conclusion": "FAILURE",
             "startedAt": "2026-12-02T10:00:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 0, "fail": 1, "pending": 0, "total": 1})

    def test_unstarted_rerun_counts_as_pending(self):
        items = [
            {"name": "check", "workflowName": "check", "status": "COMPLETED", "conclusion": "FAILURE",
             "startedAt": "2026-12-02T09:00:00Z"},
            {"name": "check", "workflowName": "check", "status": "QUEUED", "conclusion": "", "startedAt": None},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 0, "fail": 0, "pending": 1, "total": 1})

    def test_same_name_in_two_workflows_counts_twice(self):
        items = [
            {"name": "test", "workflowName": "app", "status": "COMPLETED", "conclusion": "SUCCESS",
             "startedAt": "2026-12-02T10:00:00Z"},
            {"name": "test", "workflowName": "portal", "status": "COMPLETED", "conclusion": "FAILURE",
             "startedAt": "2026-12-02T09:00:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 1, "fail": 1, "pending": 0, "total": 2})

    def test_same_workflow_in_new_suites_keeps_only_the_newest_run(self):
        # One failed run, then two passing runs of the same job; each workflow run is its own suite.
        items = [
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "workflow_id": 7,
             "id": 1, "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "workflow_id": 7,
             "id": 2, "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 300}, "workflow_id": 7,
             "id": 3, "status": "completed", "conclusion": "success", "started_at": "2026-12-02T11:00:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 1, "fail": 0, "pending": 0, "total": 1})

    def test_same_job_name_in_two_workflow_ids_counts_twice(self):
        items = [
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "workflow_id": 7,
             "id": 1, "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "workflow_id": 8,
             "id": 2, "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 1, "fail": 1, "pending": 0, "total": 2})

    def test_runs_with_no_known_workflow_fall_back_to_their_suite(self):
        # A check run from another app has no workflow: separate suites stay separate, re-runs dedupe.
        items = [
            {"name": "test", "app": {"slug": "other-ci"}, "check_suite": {"id": 100}, "id": 1,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "test", "app": {"slug": "other-ci"}, "check_suite": {"id": 200}, "id": 2,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
            {"name": "lint", "app": {"slug": "other-ci"}, "check_suite": {"id": 300}, "id": 3,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "lint", "app": {"slug": "other-ci"}, "check_suite": {"id": 300}, "id": 4,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:05:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 2, "fail": 1, "pending": 0, "total": 3})

    def test_commit_statuses_keep_newest_per_context(self):
        items = [
            # Page 1 (newest first): ci/build succeeded; older failure for ci/build is below.
            {"context": "ci/build", "state": "success", "id": 20,
             "created_at": "2026-12-02T10:00:00Z", "updated_at": "2026-12-02T10:00:00Z"},
            {"context": "ci/build", "state": "failure", "id": 10,
             "created_at": "2026-12-02T09:00:00Z", "updated_at": "2026-12-02T09:00:00Z"},
            # Separate context whose only entry is a failure.
            {"context": "ci/security", "state": "failure", "id": 15,
             "created_at": "2026-12-02T09:30:00Z", "updated_at": "2026-12-02T09:30:00Z"},
        ]
        self.assertEqual(ma.summarize_checks(items), {"pass": 1, "fail": 1, "pending": 0, "total": 2})


class ProceedTest(unittest.TestCase):
    def test_clean_pr_may_proceed(self):
        self.assertEqual(ma.proceed_reasons(facts()), [])

    def test_merged_pr_reports_only_already_merged(self):
        merged = facts(state="MERGED", author_is_you=False, is_draft=True, held_files=["CLAUDE.md"], mergeable="UNKNOWN")
        self.assertEqual(ma.proceed_reasons(merged), ["already merged"])

    def test_other_author(self):
        reasons = ma.proceed_reasons(facts(author="someone", author_is_you=False))
        self.assertEqual(reasons, ["not the author: opened by someone"])

    def test_moved_head(self):
        self.assertEqual(ma.proceed_reasons(facts(head_matches_reviewed=False)), ["head moved since the reviewed commit"])
        self.assertEqual(ma.proceed_reasons(facts(head_matches_reviewed=None)), [])

    def test_other_author_the_owner_approved(self):
        self.assertEqual(ma.proceed_reasons(facts(author="someone", author_is_you=False, author_approved=True)), [])

    def test_pending_checks_block(self):
        pending = {"pass": 2, "fail": 0, "pending": 1, "total": 3, "ran": True}
        self.assertEqual(ma.proceed_reasons(facts(checks_on_head=pending)), ["checks pending on head: 1"])

    def test_draft(self):
        self.assertEqual(ma.proceed_reasons(facts(is_draft=True)), ["draft"])

    def test_flagged_label(self):
        reasons = ma.proceed_reasons(facts(labels=["bug", "merge-lane:flagged"]))
        self.assertEqual(reasons, ["hold label: merge-lane:flagged"])

    def test_held_files_failing_checks_conflicts_and_closed(self):
        reasons = ma.proceed_reasons(facts(
            state="CLOSED",
            held_files=["CLAUDE.md"],
            mergeable="CONFLICTING",
            checks_on_head={"pass": 1, "fail": 2, "pending": 0, "total": 3, "ran": True},
        ))
        self.assertEqual(reasons, [
            "not open: CLOSED",
            "held files: CLAUDE.md",
            "checks failing on head: 2",
            "not mergeable: CONFLICTING",
        ])


class GuardrailsTest(unittest.TestCase):
    TEXT = "Solo repos (`kankunnawat/notes-repo`, `kankunnawat/agent-bar`).\nIn App One (example-org/App-One), squash.\n"

    def test_exact_repo_name_matches_any_case(self):
        self.assertEqual(
            ma.guardrails_lines("example-org/app-one", self.TEXT),
            [{"line": 2, "text": "In App One (example-org/App-One), squash."}],
        )
        self.assertEqual(len(ma.guardrails_lines("kankunnawat/notes-repo", self.TEXT)), 1)

    def test_a_prefix_or_suffix_of_a_named_repo_does_not_match(self):
        for repo in ("kankunnawat/notes", "kankunnawat/agent", "example-org/app-o", "unnawat/notes-repo"):
            self.assertEqual(ma.guardrails_lines(repo, self.TEXT), [], repo)


class Done:
    def __init__(self, returncode, stdout, stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class FakeGh:
    """Stands in for subprocess.run: answers each gh call from a table and records every call."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(list(args))
        for needle, payload in self.answers:
            if any(needle in word for word in args):
                return Done(0, payload if isinstance(payload, str) else json.dumps(payload))
        return Done(1, "", "HTTP 404: Not Found")


class GithubReadTest(unittest.TestCase):
    def fake(self, answers):
        real_run = ma.subprocess.run
        self.addCleanup(lambda: setattr(ma.subprocess, "run", real_run))
        gh = FakeGh(answers)
        ma.subprocess.run = gh
        return gh

    def pr_answers(self, author="me", head=HEAD, files=None, check_runs=None, branch_sha=TRUNK):
        claude = base64.b64encode(b"## PR gate\nRules: `docs/gate.md`\n").decode()
        if check_runs is None:
            check_runs = [{"status": "completed", "conclusion": "success"}]
        answers = [
            ("nameWithOwner", {"nameWithOwner": "o/r", "defaultBranchRef": {"name": "dev"}}),
            ("contents/CLAUDE.md", {"type": "file", "content": claude}),
            ("/files", [files or [{"filename": "src/a.py"}]]),
            ("/check-runs", [{"check_runs": check_runs}]),
            ("/statuses", [[]]),
            ("headRefOid", {"number": 7, "state": "OPEN", "author": {"login": author}, "headRefOid": head,
                            "isDraft": False, "mergeable": "MERGEABLE", "baseRefName": "dev", "labels": []}),
            ("user", "me\n"),
            ("/actions/runs", [{"workflow_runs": []}]),
        ]
        if branch_sha is not None:
            answers.append(("/branches/", {"commit": {"sha": branch_sha}}))
        return answers

    def precheck(self, *argv):
        return ma.precheck(ma.build_parser().parse_args(["precheck", "7", "--repo", "o/r", *argv]))

    def test_clean_pr_at_the_reviewed_head_may_proceed(self):
        self.fake(self.pr_answers())
        out = self.precheck("--reviewed-head", HEAD)
        self.assertTrue(out["ok_to_proceed"], out["reasons"])
        self.assertTrue(out["base_is_default"])

    def test_moved_head_blocks(self):
        self.fake(self.pr_answers(head="b" * 40))
        out = self.precheck("--reviewed-head", HEAD)
        self.assertIn("head moved since the reviewed commit", out["reasons"])

    def test_renamed_instruction_file_and_linked_gate_file_hold_the_pr(self):
        files = [{"filename": "docs/old.md", "previous_filename": "CLAUDE.md"}, {"filename": "docs/gate.md"}]
        self.fake(self.pr_answers(files=files))
        self.assertEqual(self.precheck()["held_files"], ["CLAUDE.md", "docs/gate.md"])

    def test_short_reviewed_head_is_refused(self):
        self.fake(self.pr_answers())
        with self.assertRaises(ma.Failure):
            self.precheck("--reviewed-head", HEAD[:12])

    def test_base_other_than_the_default_branch_is_reported(self):
        answers = self.pr_answers()
        answers[0] = ("nameWithOwner", {"nameWithOwner": "o/r", "defaultBranchRef": {"name": "main"}})
        self.fake(answers)
        self.assertFalse(self.precheck()["base_is_default"])

    def test_commit_statuses_and_every_page_of_check_runs_count(self):
        answers = self.pr_answers()
        answers[3] = ("/check-runs", [
            {"check_runs": [{"status": "completed", "conclusion": "success"}]},
            {"check_runs": [{"status": "completed", "conclusion": "failure"}]},
        ])
        answers[4] = ("/statuses", [[{"state": "pending"}]])
        self.fake(answers)
        out = self.precheck()
        self.assertEqual(out["checks_on_head"], {"pass": 1, "fail": 1, "pending": 1, "total": 3, "ran": True})
        self.assertFalse(out["ok_to_proceed"])

    def test_paginated_commit_statuses_detect_failure_on_page_2(self):
        answers = self.pr_answers()
        # Replace status entry with paginated /statuses?per_page=100 response (2 pages).
        answers[4] = ("/statuses?per_page=100", [
            [
                {"context": "ci/build", "state": "success", "id": 200,
                 "created_at": "2026-12-02T10:00:00Z", "updated_at": "2026-12-02T10:00:00Z"},
            ],
            [
                # Older failure for ci/build (must NOT override newer success on page 1)
                {"context": "ci/build", "state": "failure", "id": 100,
                 "created_at": "2026-12-02T09:00:00Z", "updated_at": "2026-12-02T09:00:00Z"},
                # Distinct failing context on page 2 (must NOT be missed)
                {"context": "ci/e2e", "state": "failure", "id": 150,
                 "created_at": "2026-12-02T09:30:00Z", "updated_at": "2026-12-02T09:30:00Z"},
            ],
        ])
        gh = self.fake(answers)
        out = self.precheck()
        self.assertEqual(out["checks_on_head"], {"pass": 2, "fail": 1, "pending": 0, "total": 3, "ran": True})
        self.assertFalse(out["ok_to_proceed"])
        self.assertTrue(
            any("--paginate" in call and any("/statuses?per_page=100" in w for w in call) for call in gh.calls),
            gh.calls,
        )

    def suite_answers(self, check_runs, workflow_runs):
        answers = [a for a in self.pr_answers(check_runs=check_runs) if a[0] != "/actions/runs"]
        answers.append(("/actions/runs", [{"workflow_runs": workflow_runs}]))
        return answers

    def test_failed_run_then_two_passing_runs_in_new_suites_passes(self):
        # PR 19 review: each workflow run is a new check suite, so grouping by suite kept the old failure.
        runs = [
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "id": 1,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "id": 2,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
            {"name": "check", "app": {"slug": "github-actions"}, "check_suite": {"id": 300}, "id": 3,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T11:00:00Z"},
        ]
        workflow_runs = [
            {"id": 11, "check_suite_id": 100, "workflow_id": 7},
            {"id": 12, "check_suite_id": 200, "workflow_id": 7},
            {"id": 13, "check_suite_id": 300, "workflow_id": 7},
        ]
        gh = self.fake(self.suite_answers(runs, workflow_runs))
        out = self.precheck()
        self.assertEqual(out["checks_on_head"], {"pass": 1, "fail": 0, "pending": 0, "total": 1, "ran": True})
        self.assertTrue(out["ok_to_proceed"], out["reasons"])
        self.assertTrue(
            any("--paginate" in call and any(f"actions/runs?head_sha={HEAD}" in w for w in call) for call in gh.calls),
            gh.calls,
        )

    def two_runs_of_one_workflow(self, first, second):
        runs = [
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "id": 1,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "id": 2,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
        ]
        workflow_runs = [
            {"id": 11, "check_suite_id": 100, "workflow_id": 7, **first},
            {"id": 12, "check_suite_id": 200, "workflow_id": 7, **second},
        ]
        return self.suite_answers(runs, workflow_runs)

    def test_passing_push_on_another_branch_keeps_the_trunk_failure(self):
        # Astra review of PR 19: another branch at the trunk tip ran the same workflow later and passed.
        self.fake(self.two_runs_of_one_workflow(
            {"event": "push", "head_branch": "dev"},
            {"event": "push", "head_branch": "release/1"},
        ))
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual((ci["pass"], ci["fail"], ci["failing"]), (1, 1, ["test"]))

    def test_passing_push_run_keeps_a_failed_pull_request_run_on_the_head(self):
        self.fake(self.two_runs_of_one_workflow(
            {"event": "pull_request", "head_branch": "feat"},
            {"event": "push", "head_branch": "feat"},
        ))
        self.assertEqual(self.precheck()["checks_on_head"]["fail"], 1)

    def test_rerun_on_the_same_branch_and_trigger_replaces_the_failure(self):
        self.fake(self.two_runs_of_one_workflow(
            {"event": "push", "head_branch": "dev"},
            {"event": "push", "head_branch": "dev"},
        ))
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual((ci["pass"], ci["fail"], ci["failing"]), (1, 0, []))

    def test_same_job_name_in_two_workflows_keeps_the_failure(self):
        runs = [
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "id": 1,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-02T09:00:00Z"},
            {"name": "test", "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "id": 2,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-02T10:00:00Z"},
        ]
        workflow_runs = [
            {"id": 11, "check_suite_id": 100, "workflow_id": 7},
            {"id": 12, "check_suite_id": 200, "workflow_id": 8},
        ]
        self.fake(self.suite_answers(runs, workflow_runs))
        out = self.precheck()
        self.assertEqual(out["checks_on_head"], {"pass": 1, "fail": 1, "pending": 0, "total": 2, "ran": True})
        self.assertFalse(out["ok_to_proceed"])

    def test_imported_instruction_file_is_read_for_the_gate(self):
        answers = self.pr_answers()
        answers[1] = ("contents/CLAUDE.md", {"type": "file", "content": base64.b64encode(b"@docs/rules.md\n").decode()})
        rules = base64.b64encode(b"## Merge\nSee `docs/land.md`.\n").decode()
        answers.insert(1, ("contents/docs/rules.md", {"type": "file", "content": rules}))
        self.fake(answers)
        out = ma.doctor(ma.build_parser().parse_args(["doctor", "--repo", "o/r"]))
        self.assertEqual(out["gate_files"], ["docs/land.md", "docs/rules.md"])
        self.assertEqual(out["default_branch"], "dev")

    def test_doctor_reports_hand_over_and_held_patterns_and_precheck_uses_them(self):
        answers = self.pr_answers(files=[{"filename": "scripts/gates/x.test.ts"}, {"filename": "docs/runbooks/r.md"}])
        claude = (
            b"- Close-out: PR, review, merge.\n"
            b"  The approval covers a PR that changes nothing under `docs/runbooks/` and no path in the \"infra and gates\" list of `rules/routing.md`.\n"
            b"  Agents use `.agents/skills/land/SKILL.md`; a general merge skill hands over to it."
        )
        answers[1] = ("contents/CLAUDE.md", {"type": "file", "content": base64.b64encode(claude).decode()})
        routing = base64.b64encode(b"T2 patterns, infra and gates: `scripts/**`.\n").decode()
        answers.insert(1, ("contents/rules/routing.md", {"type": "file", "content": routing}))
        self.fake(answers)
        out = ma.doctor(ma.build_parser().parse_args(["doctor", "--repo", "o/r"]))
        self.assertEqual([hit["skill"] for hit in out["hand_over"]], [".agents/skills/land"])
        self.assertEqual(out["held_patterns"], ["docs/runbooks/", "scripts/**"])
        self.assertEqual(self.precheck()["held_files"], ["docs/runbooks/r.md", "scripts/gates/x.test.ts"])

    def queue_answers(self):
        listed = [
            {"number": 9, "title": "newer", "headRefOid": "c" * 40, "baseRefName": "dev", "isDraft": False, "labels": [],
             "mergeable": "MERGEABLE", "statusCheckRollup": [], "author": {"login": "me"}, "createdAt": "2026-02-01T00:00:00Z"},
            {"number": 8, "title": "theirs", "headRefOid": "d" * 40, "baseRefName": "dev", "isDraft": False, "labels": [],
             "mergeable": "MERGEABLE", "statusCheckRollup": [], "author": {"login": "someone"}, "createdAt": "2026-01-15T00:00:00Z"},
            {"number": 7, "title": "older", "headRefOid": HEAD, "baseRefName": "dev", "isDraft": True,
             "labels": [{"name": "review:flagged"}], "mergeable": "MERGEABLE", "statusCheckRollup": [],
             "author": {"login": "me"}, "createdAt": "2026-01-01T00:00:00Z"},
        ]
        answers = self.pr_answers(files=[{"filename": ".github/ci.yml"}])
        answers.insert(0, ("createdAt", listed))
        return answers

    def test_queue_lists_only_your_prs_oldest_first_with_hold_reasons(self):
        self.fake(self.queue_answers())
        out = ma.queue(ma.build_parser().parse_args(["queue", "--repo", "o/r"]))
        self.assertEqual([row["number"] for row in out["open_prs"]], [7, 9])
        self.assertEqual(out["open_prs"][0]["hold_reasons"], ["draft", "held files: .github/ci.yml", "hold label: review:flagged"])
        self.assertEqual(out["open_prs"][1]["held_files"], [".github/ci.yml"])

    def test_queue_takes_no_author_flag(self):
        with self.assertRaises(ma.Failure):
            ma.build_parser().parse_args(["queue", "--author", "someone"])

    def test_doctor_and_queue_only_make_known_reads(self):
        gh = self.fake(self.queue_answers())
        ma.doctor(ma.build_parser().parse_args(["doctor", "--repo", "o/r"]))
        ma.queue(ma.build_parser().parse_args(["queue", "--repo", "o/r"]))
        self.assertTrue(gh.calls)
        for call in gh.calls:
            self.assertEqual(call[0], "gh", call)
            self.assertIsNone(ma.read_only_refusal(call), call)

    def test_no_checks_on_head_warns(self):
        self.fake(self.pr_answers(check_runs=[]))
        out = self.precheck()
        self.assertFalse(out["checks_on_head"]["ran"])
        self.assertEqual(len(out["warnings"]), 1)

    def test_other_author_blocks_unless_that_login_is_approved(self):
        self.fake(self.pr_answers(author="someone"))
        self.assertIn("not the author: opened by someone", self.precheck()["reasons"])
        self.assertIn("not the author: opened by someone", self.precheck("--approved-author", "another")["reasons"])
        self.assertTrue(self.precheck("--approved-author", "someone")["ok_to_proceed"])

    def test_every_call_is_a_known_read(self):
        gh = self.fake(self.pr_answers())
        self.precheck()
        self.assertTrue(gh.calls)
        for call in gh.calls:
            self.assertIsNone(ma.read_only_refusal(call), call)

    def test_default_branch_ci_green(self):
        self.fake(self.pr_answers(check_runs=[
            {"name": "ci", "status": "completed", "conclusion": "success"},
            {"name": "lint", "status": "completed", "conclusion": "success"},
        ]))
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual(ci, {
            "branch": "dev",
            "sha": TRUNK,
            "pass": 2,
            "fail": 0,
            "pending": 0,
            "total": 2,
            "ran": True,
            "failing": [],
        })

    def test_default_branch_ci_failing(self):
        self.fake(self.pr_answers(check_runs=[
            {"name": "ci", "status": "completed", "conclusion": "failure"},
            {"name": "lint", "status": "completed", "conclusion": "success"},
        ]))
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual(ci, {
            "branch": "dev",
            "sha": TRUNK,
            "pass": 1,
            "fail": 1,
            "pending": 0,
            "total": 2,
            "ran": True,
            "failing": ["ci"],
        })

    def test_default_branch_ci_counts_only_trunk_ci_runs(self):
        # A real trunk tip: push CI passed, while a Dependabot update (event "dynamic") and a
        # comment-triggered rerun (event "issue_comment") failed on the same commit.
        runs = [
            {"name": "dev push checks", "app": {"slug": "github-actions"}, "check_suite": {"id": 1}, "id": 1,
             "status": "completed", "conclusion": "success", "started_at": "2026-12-17T09:00:00Z"},
            {"name": "queue checks", "app": {"slug": "github-actions"}, "check_suite": {"id": 2}, "id": 2,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-17T09:00:00Z"},
            {"name": "Dependabot", "app": {"slug": "github-actions"}, "check_suite": {"id": 3}, "id": 3,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-17T09:05:00Z"},
            {"name": "re-run mobile evidence", "app": {"slug": "github-actions"}, "check_suite": {"id": 4}, "id": 4,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-17T10:00:00Z"},
            {"name": "external", "app": {"slug": "other-ci"}, "check_suite": {"id": 9}, "id": 9,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-17T09:00:00Z"},
        ]
        workflow_runs = [
            {"id": 11, "check_suite_id": 1, "workflow_id": 7, "event": "push"},
            {"id": 12, "check_suite_id": 2, "workflow_id": 8, "event": "merge_group"},
            {"id": 13, "check_suite_id": 3, "workflow_id": 9, "event": "dynamic"},
            {"id": 14, "check_suite_id": 4, "workflow_id": 10, "event": "issue_comment"},
        ]
        answers = self.suite_answers(runs, workflow_runs)
        answers.insert(4, ("/statuses", [[{"context": "ci/legacy", "state": "failure", "id": 5}]]))
        self.fake(answers)
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual(ci["failing"], ["ci/legacy", "external", "queue checks"])
        self.assertEqual((ci["pass"], ci["fail"], ci["total"]), (1, 3, 4))

    def test_pr_head_still_counts_every_trigger(self):
        runs = [
            {"name": "re-run mobile evidence", "app": {"slug": "github-actions"}, "check_suite": {"id": 4}, "id": 4,
             "status": "completed", "conclusion": "failure", "started_at": "2026-12-17T10:00:00Z"},
        ]
        workflow_runs = [{"id": 14, "check_suite_id": 4, "workflow_id": 10, "event": "issue_comment"}]
        self.fake(self.suite_answers(runs, workflow_runs))
        self.assertEqual(self.precheck()["checks_on_head"]["fail"], 1)

    def test_default_branch_ci_no_checks(self):
        self.fake(self.pr_answers(check_runs=[]))
        ci = ma.default_branch_ci("o/r", "dev")
        self.assertEqual(ci, {
            "branch": "dev",
            "sha": TRUNK,
            "pass": 0,
            "fail": 0,
            "pending": 0,
            "total": 0,
            "ran": False,
            "failing": [],
        })

    def test_default_branch_ci_missing_branch_returns_none(self):
        self.fake(self.pr_answers(branch_sha=None))
        self.assertIsNone(ma.default_branch_ci("o/r", "dev"))

    def test_doctor_and_queue_include_default_branch_ci(self):
        answers = self.queue_answers()
        self.fake(answers)
        doc = ma.doctor(ma.build_parser().parse_args(["doctor", "--repo", "o/r"]))
        q = ma.queue(ma.build_parser().parse_args(["queue", "--repo", "o/r"]))
        expected = {
            "branch": "dev",
            "sha": TRUNK,
            "pass": 1,
            "fail": 0,
            "pending": 0,
            "total": 1,
            "ran": True,
            "failing": [],
        }
        self.assertEqual(doc["default_branch_ci"], expected)
        self.assertEqual(q["default_branch_ci"], expected)


class ReadOnlyTest(unittest.TestCase):
    def test_reads_are_allowed(self):
        for args in (
            ["gh", "repo", "view", "--json", "nameWithOwner"],
            ["gh", "pr", "list", "--repo", "o/r", "--json", "number"],
            ["gh", "pr", "view", "7", "--repo", "o/r", "--json", "state"],
            ["gh", "api", "repos/o/r/pulls/7/files?per_page=100"],
            ["gh", "api", "repos/o/r/branches/dev"],
            ["gh", "api", "repos/o/r/branches/release%2F1.0"],
            ["gh", "api", "--paginate", "--slurp", "repos/o/r/commits/abc/check-runs"],
            ["gh", "api", "--paginate", "--slurp", "repos/o/r/commits/abc/statuses?per_page=100"],
            ["gh", "api", "--paginate", "--slurp", "repos/o/r/actions/runs?head_sha=abc&per_page=100"],
            ["gh", "api", "user", "--jq", ".login"],
        ):
            self.assertIsNone(ma.read_only_refusal(args), args)

    def test_writes_are_refused_before_they_run(self):
        ran = []
        real_run = ma.subprocess.run
        self.addCleanup(lambda: setattr(ma.subprocess, "run", real_run))
        ma.subprocess.run = lambda *a, **k: ran.append(a)
        for args in (
            ["gh", "pr", "merge", "7", "--squash"],
            ["gh", "pr", "comment", "7", "--body", "x"],
            ["gh", "pr", "edit", "7", "--add-label", "x"],
            ["gh", "api", "--method", "POST", "repos/o/r/issues/7/comments"],
            ["gh", "api", "-X", "DELETE", "repos/o/r/git/refs/heads/x"],
            ["gh", "api", "-X", "PUT", "repos/o/r/branches/dev/protection"],
            ["gh", "api", "-XPOST", "repos/o/r/issues/7/comments"],
            ["gh", "api", "--method=POST", "repos/o/r/issues/7/comments"],
            ["gh", "api", "repos/o/r/issues/7/comments", "--field=body=x"],
            ["gh", "api", "repos/o/r/issues/7/comments", "-H", "X-Test: 1"],
            ["gh", "api", "repos/o/r/pulls", "repos/o/r/issues"],
            ["gh", "pr", "view", "7", "--web"],
            ["gh", "repo", "view", "-w"],
            ["gh", "repo", "delete", "o/r"],
            ["gh", "api", "repos/o/r/issues/7/comments", "-f", "body=x"],
            ["gh", "api", "repos/o/r/issues/7/labels", "--input", "file.json"],
            ["gh", "api", "graphql", "-F", "query=mutation"],
            ["gh", "api", "graphql"],
            ["git", "push", "origin", "main"],
            ["git", "status"],
        ):
            with self.assertRaises(ma.Failure, msg=args):
                ma.run(args)
        self.assertEqual(ran, [])

    def test_script_never_uses_a_shell_and_has_one_subprocess_door(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)
        self.assertEqual(source.count("subprocess."), 1, "every command must go through run()")
        self.assertNotIn("os.system", source)
        self.assertNotIn("Popen", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
