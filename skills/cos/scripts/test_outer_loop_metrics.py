#!/usr/bin/env python3
"""Offline unit tests for outer_loop_metrics.py (zero network calls)."""

import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT = Path(__file__).resolve().parent / "outer_loop_metrics.py"
_spec = importlib.util.spec_from_file_location("outer_loop_metrics", SCRIPT)
olm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(olm)


def make_pr(
    number=1,
    title="feat(core): add feature",
    branch="feat/core-add-feature",
    labels=None,
    commits=None,
    comments=None,
    reviews=None,
    merged_at="2026-12-15T12:00:00Z",
    author="kankunnawat",
):
    return {
        "number": number,
        "title": title,
        "headRefName": branch,
        "mergedAt": merged_at,
        "labels": [{"name": name} for name in (labels or [])],
        "author": {"login": author},
        "commits": commits if commits is not None else [],
        "comments": comments if comments is not None else [],
        "reviews": reviews if reviews is not None else [],
    }


class RosterParsingTest(unittest.TestCase):
    ROSTER = """# Chief of staff roster

## Machines

| Machine | Cores | Budget flags |
|---|---|---|
| mac-1 | 10 | --max 4 |

## Areas

| Area | Repo | Mode | Provider | Manual | Lead thread | State |
|---|---|---|---|---|---|---|
| hausback | duopreneur/hausback-core | batch | default | areas/hausback.md | t1 | active (before that hold since 2026-11-20) |
| alphaos | duopreneur/AlphaOS | watch | default | none | t2 | hold since 2026-12-14 (before that active) |
| discovery | duopreneur/agentic-discovery | watch | default | areas/d.md | t3 | active |
| suite | duopreneur/hausback-suite (~/Personal/development/hausback-suite) | watch | default | none | none | active, watch only |
| workflow | org/tools (~/.config/tools) and org/claude-kit (~/.claude-kit) | watch | default | areas/w.md | t4 | active |
| paused-area | org/paused-repo | watch | default | none | none | on hold since 2026-12-10 |

```markdown
| Area | Repo | State |
|---|---|---|
| fake | fake/inside-fence | active |
```
"""

    def test_extracts_active_repos_and_skips_hold_and_local_paths(self):
        repos = olm.parse_roster_repos(self.ROSTER)
        self.assertEqual(
            repos,
            [
                "duopreneur/hausback-core",
                "duopreneur/agentic-discovery",
                "duopreneur/hausback-suite",
                "org/tools",
                "org/claude-kit",
            ],
        )

    def test_deduplicates_and_handles_empty_roster(self):
        text = (
            "| Area | Repo | State |\n"
            "|---|---|---|\n"
            "| a | `owner/one` | active |\n"
            "| b | owner/one | active |\n"
            "| c | owner/two | hold |\n"
        )
        self.assertEqual(olm.parse_roster_repos(text), ["owner/one"])
        self.assertEqual(olm.parse_roster_repos("# No tables here\n"), [])


class EscapeClassificationTest(unittest.TestCase):
    def test_reverts(self):
        self.assertEqual(olm.classify_escape(make_pr(title='Revert "feat: add foo"', branch="revert-12-feat-foo")), "revert")
        self.assertEqual(olm.classify_escape(make_pr(title="revert(api): undo change", branch="fix/undo")), "revert")
        self.assertEqual(olm.classify_escape(make_pr(title="undo broken deploy", branch="revert/pr-99")), "revert")

    def test_hotfixes(self):
        self.assertEqual(olm.classify_escape(make_pr(title="fix(auth): patch token check", branch="hotfix/auth-token")), "hotfix")
        self.assertEqual(olm.classify_escape(make_pr(title="hotfix(billing): stop double charge", branch="fix/billing")), "hotfix")
        self.assertEqual(olm.classify_escape(make_pr(title="[hotfix] patch prod crash", branch="patch/prod")), "hotfix")

    def test_dev_red(self):
        self.assertEqual(olm.classify_escape(make_pr(title="fix(ci): restore dev red after merge", branch="fix/ci-1")), "dev-red")
        self.assertEqual(olm.classify_escape(make_pr(title="ci: repair failing test", branch="fix/dev-red-seed")), "dev-red")
        self.assertEqual(olm.classify_escape(make_pr(title="fix: unblock dev-red migration", branch="fix/mig")), "dev-red")

    def test_fix_forward(self):
        self.assertEqual(olm.classify_escape(make_pr(title="fix: fix-forward missing null guard", branch="fix/null")), "fix-forward")
        self.assertEqual(olm.classify_escape(make_pr(title="fix(ui): follow-up fix for #88", branch="fix/ui-88")), "fix-forward")
        self.assertEqual(olm.classify_escape(make_pr(title="fix(api): handle edge case", branch="fix/fix-forward-88")), "fix-forward")

    def test_normal_feature_and_fix_not_misclassified(self):
        for title, branch in (
            ("feat(auth): add login", "feat/auth-login"),
            ("fix(api): handle null payload", "fix/api-null-payload"),
            ("chore(deps): bump pytest", "chore/deps-pytest"),
            ("docs(runbook): explain hotfix and fix-forward policy", "docs/hotfix-guide"),
            ("docs: note dev red handling in lead skill", "docs/lead-dev-red"),
            ("feat(ci): support hotfix branch detection", "feat/hotfix-detect"),
        ):
            with self.subTest(title=title, branch=branch):
                self.assertIsNone(olm.classify_escape(make_pr(title=title, branch=branch)))


class ReviewRoundsTest(unittest.TestCase):
    def test_clean_first_pass_is_zero(self):
        pr = make_pr(
            commits=[{"committedDate": "2026-12-15T05:31:00Z", "messageHeadline": "fix: guard"}],
            comments=[{"createdAt": "2026-12-15T06:00:00Z", "body": "GATE-REVIEW: PASS at abc, 0 blocker"}],
        )
        self.assertEqual(olm.estimate_review_rounds(pr), 0)

    def test_post_review_fix_and_rereview_counts_rounds(self):
        pr = make_pr(
            commits=[
                {"committedDate": "2026-12-15T05:00:00Z", "messageHeadline": "feat: initial"},
                {"committedDate": "2026-12-15T06:10:00Z", "messageHeadline": "fix: address finding 1"},
                {"committedDate": "2026-12-15T06:15:00Z", "messageHeadline": "test: cover finding 1"},
                {"committedDate": "2026-12-15T07:10:00Z", "messageHeadline": "fix: address finding 2"},
            ],
            comments=[
                {"createdAt": "2026-12-15T06:00:00Z", "body": "AOS-REVIEW: CONCERN at aaa"},
                {"createdAt": "2026-12-15T07:00:00Z", "body": "AOS-REVIEW: CONCERN at bbb"},
                {"createdAt": "2026-12-15T08:00:00Z", "body": "AOS-REVIEW: PASS at ccc"},
            ],
        )
        self.assertEqual(olm.estimate_review_rounds(pr), 2)

    def test_base_merge_commit_after_review_does_not_add_round(self):
        pr = make_pr(
            commits=[
                {"committedDate": "2026-12-15T05:00:00Z", "messageHeadline": "feat: initial"},
                {"committedDate": "2026-12-15T06:30:00Z", "messageHeadline": "Merge branch 'dev' into feat/x"},
            ],
            reviews=[{"submittedAt": "2026-12-15T06:00:00Z", "state": "APPROVED"}],
        )
        self.assertEqual(olm.estimate_review_rounds(pr), 0)

    def test_post_review_commit_without_second_comment_counts_as_one(self):
        pr = make_pr(
            commits=[
                {"committedDate": "2026-12-15T05:00:00Z", "messageHeadline": "feat: initial"},
                {"committedDate": "2026-12-15T06:30:00Z", "messageHeadline": "fix: review fix"},
            ],
            reviews=[{"submittedAt": "2026-12-15T06:00:00Z", "state": "CHANGES_REQUESTED"}],
        )
        self.assertEqual(olm.estimate_review_rounds(pr), 1)

    def test_two_verdicts_on_same_unchanged_head_count_as_zero_rounds(self):
        # Fresh review + independent gate verdict on the same head with zero intervening commits.
        same_head_pr = make_pr(
            commits=[{"committedDate": "2026-12-15T05:00:00Z", "messageHeadline": "feat: change"}],
            comments=[
                {"createdAt": "2026-12-15T06:00:00Z", "body": "AOS-REVIEW: PASS at aaa"},
                {"createdAt": "2026-12-15T06:10:00Z", "body": "AOS-GATE: PASS at aaa"},
            ],
        )
        self.assertEqual(olm.estimate_review_rounds(same_head_pr), 0)

        # Contrast: review -> fix commit -> re-review counts as 1 round.
        one_round_pr = make_pr(
            commits=[
                {"committedDate": "2026-12-15T05:00:00Z", "messageHeadline": "feat: change"},
                {"committedDate": "2026-12-15T06:30:00Z", "messageHeadline": "fix: address finding"},
            ],
            comments=[
                {"createdAt": "2026-12-15T06:00:00Z", "body": "AOS-REVIEW: CONCERN at aaa"},
                {"createdAt": "2026-12-15T07:00:00Z", "body": "AOS-REVIEW: PASS at bbb"},
                {"createdAt": "2026-12-15T07:05:00Z", "body": "AOS-GATE: PASS at bbb"},
            ],
        )
        self.assertEqual(olm.estimate_review_rounds(one_round_pr), 1)

    def test_missing_timestamps_or_no_reviews_returns_none(self):
        self.assertIsNone(olm.estimate_review_rounds(make_pr()))
        self.assertIsNone(olm.estimate_review_rounds({"number": 1, "title": "x"}))
        pr_no_commit_ts = make_pr(
            commits=[{"messageHeadline": "feat: x"}],
            comments=[{"createdAt": "2026-12-15T06:00:00Z", "body": "VERDICT: PASS at aaa"}],
        )
        self.assertIsNone(olm.estimate_review_rounds(pr_no_commit_ts))


class FlaggedAndMetricsTest(unittest.TestCase):
    def test_is_flagged_or_held_detects_labels_and_owner_markers(self):
        self.assertTrue(olm.is_flagged_or_held(make_pr(labels=["review:flagged"])))
        self.assertTrue(olm.is_flagged_or_held(make_pr(labels=["merge-lane:flagged"])))
        self.assertTrue(olm.is_flagged_or_held(make_pr(labels=["on-hold"])))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge #42"}]), repo="duopreneur/AlphaOS"))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge AlphaOS#42"}]), repo="duopreneur/AlphaOS"))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge duopreneur/AlphaOS#42"}]), repo="duopreneur/AlphaOS"))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "Approve merge #42"}]), repo="duopreneur/AlphaOS"))
        # Unrelated PR numbers and other repos must NOT match.
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge #99"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge OtherRepo#42"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "merge other/AlphaOS#42"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "Approve merge #99"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "#99 was approved by the owner"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "OtherRepo#42 was approved by the owner"}]), repo="duopreneur/AlphaOS"))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "#42 was approved by the owner"}]), repo="duopreneur/AlphaOS"))
        self.assertTrue(olm.is_flagged_or_held(make_pr(number=42, comments=[{"body": "Approved by the owner"}]), repo="duopreneur/AlphaOS"))
        self.assertFalse(olm.is_flagged_or_held(make_pr(
            number=42,
            labels=["agent:gemini"],
            comments=[{"body": "GATE-REVIEW: PASS at aaa, 0 blocker, 0 important"}],
        ), repo="duopreneur/AlphaOS"))

    def test_percentile_math(self):
        self.assertIsNone(olm.percentile([], 50))
        self.assertEqual(olm.percentile([3], 50), 3.0)
        self.assertEqual(olm.percentile([3], 95), 3.0)
        self.assertEqual(olm.percentile([0, 1, 2], 50), 1.0)
        self.assertEqual(olm.percentile([0, 1, 2], 95), 1.9)
        self.assertEqual(olm.percentile([0, 0, 1, 2], 50), 0.5)
        self.assertEqual(olm.percentile([0, 1, 1, 2, 3, 5, 8, 10, 12, 20], 50), 4.0)
        self.assertEqual(olm.percentile([0, 1, 1, 2, 3, 5, 8, 10, 12, 20], 95), 16.4)

    def test_empty_repo_metrics(self):
        row = olm.compute_repo_metrics("owner/empty", [], 7)
        self.assertEqual(row["merged_count"], 0)
        self.assertEqual(row["escape_count"], 0)
        self.assertIsNone(row["escapes_per_50_merges"])
        self.assertIsNone(row["review_rounds_p50"])
        self.assertIsNone(row["review_rounds_p95"])
        self.assertEqual(row["flagged_count"], 0)
        self.assertIsNone(row["zero_human_share"])
        self.assertIn("shared", row["shared_login_caveat"].lower())

    def test_repo_metrics_and_rendering(self):
        prs = [
            make_pr(
                number=10,
                title="feat: clean",
                commits=[{"committedDate": "2026-12-15T01:00:00Z"}],
                comments=[{"createdAt": "2026-12-15T02:00:00Z", "body": "GATE-REVIEW: PASS"}],
            ),
            make_pr(
                number=11,
                title='Revert "feat: bad"',
                branch="revert-9-bad",
                labels=["review:flagged"],
                commits=[
                    {"committedDate": "2026-12-15T01:00:00Z"},
                    {"committedDate": "2026-12-15T03:00:00Z"},
                ],
                comments=[
                    {"createdAt": "2026-12-15T02:00:00Z", "body": "VERDICT: CONCERN"},
                    {"createdAt": "2026-12-15T04:00:00Z", "body": "VERDICT: PASS"},
                ],
            ),
            make_pr(
                number=12,
                title="fix: normal bug",
                commits=[{"committedDate": "2026-12-15T01:00:00Z"}],
                comments=[{"createdAt": "2026-12-15T02:00:00Z", "body": "Proof: PASS"}],
            ),
            make_pr(
                number=13,
                title="fix: follow-up fix for #10",
                commits=[
                    {"committedDate": "2026-12-15T01:00:00Z"},
                    {"committedDate": "2026-12-15T03:00:00Z"},
                    {"committedDate": "2026-12-15T05:00:00Z"},
                ],
                comments=[
                    {"createdAt": "2026-12-15T02:00:00Z", "body": "AOS-REVIEW: CONCERN"},
                    {"createdAt": "2026-12-15T04:00:00Z", "body": "AOS-REVIEW: CONCERN"},
                    {"createdAt": "2026-12-15T06:00:00Z", "body": "AOS-REVIEW: PASS"},
                ],
            ),
        ]
        row = olm.compute_repo_metrics("owner/app", prs, 7)
        self.assertEqual(row["merged_count"], 4)
        self.assertEqual(row["escape_count"], 2)
        self.assertEqual(row["escapes_per_50_merges"], 25.0)
        self.assertEqual(row["review_rounds_sampled"], 4)
        self.assertEqual(row["review_rounds_p50"], 0.5)
        self.assertEqual(row["review_rounds_p95"], 1.85)
        self.assertEqual(row["flagged_count"], 1)
        self.assertEqual(row["zero_human_share"], 0.75)

        md = olm.format_markdown([row])
        self.assertIn("owner/app", md)
        self.assertIn("25.0", md)
        self.assertIn("75.0%", md)
        self.assertIn("owner/app#11 [revert]", md)
        self.assertIn("owner/app#13 [fix-forward]", md)
        self.assertIn(olm.SHARED_LOGIN_CAVEAT, md)

    def test_cli_json_and_markdown_offline_with_fake_fetch(self):
        real_fetch = olm.fetch_merged_prs
        self.addCleanup(lambda: setattr(olm, "fetch_merged_prs", real_fetch))
        calls = []

        def fake_fetch(repo, since_date, until_date=None):
            calls.append((repo, since_date, until_date))
            return [make_pr(number=5, title="feat: ok")], False

        olm.fetch_merged_prs = fake_fetch

        with tempfile.TemporaryDirectory() as tmp:
            roster = Path(tmp) / "roster.md"
            roster.write_text(
                "| Area | Repo | State |\n|---|---|---|\n| a | o/one | active |\n| b | o/two | hold |\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = olm.main(["--roster", str(roster), "--repo", "o/extra", "--days", "7", "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual([r["repo"] for r in payload["repos"]], ["o/extra", "o/one"])
            self.assertEqual(payload["shared_login_caveat"], olm.SHARED_LOGIN_CAVEAT)
            self.assertEqual([repo for repo, _, _ in calls], ["o/extra", "o/one"])
            self.assertTrue(all(until is not None for _, _, until in calls))

            buf_md = io.StringIO()
            with redirect_stdout(buf_md):
                code_md = olm.main(["--repo", "o/one", "--days", "7"])
            self.assertEqual(code_md, 0)
            self.assertIn("| o/one |", buf_md.getvalue())

    def test_days_window_covers_exactly_that_many_calendar_dates(self):
        real_fetch = olm.fetch_merged_prs
        self.addCleanup(lambda: setattr(olm, "fetch_merged_prs", real_fetch))
        calls = []

        def fake_fetch(repo, since_date, until_date=None):
            calls.append((since_date, until_date))
            return [], False

        olm.fetch_merged_prs = fake_fetch
        real_env = os.environ.get("OUTER_LOOP_TODAY")
        self.addCleanup(
            lambda: os.environ.__setitem__("OUTER_LOOP_TODAY", real_env)
            if real_env is not None
            else os.environ.pop("OUTER_LOOP_TODAY", None)
        )
        os.environ["OUTER_LOOP_TODAY"] = "2026-12-15"
        for days, since in ((7, "2026-12-09"), (1, "2026-12-15")):
            calls.clear()
            with redirect_stdout(io.StringIO()):
                self.assertEqual(olm.main(["--repo", "o/one", "--days", str(days), "--json"]), 0)
            self.assertEqual(calls, [(since, "2026-12-15")])

    def test_read_only_guard_and_single_subprocess_door(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)
        self.assertEqual(source.count("subprocess."), 1)
        self.assertIsNone(olm.read_only_refusal(["gh", "pr", "list", "--repo", "o/r", "--state", "merged"]))
        for bad in (
            ["gh", "pr", "merge", "1"],
            ["gh", "pr", "comment", "1", "--body", "x"],
            ["gh", "pr", "list", "--web"],
            ["gh", "api", "repos/o/r/issues"],
            ["git", "push"],
        ):
            self.assertIsNotNone(olm.read_only_refusal(bad), bad)

    def test_fetch_merged_prs_passes_both_bounds_on_initial_query_and_splits_busy_windows(self):
        real_run = olm.subprocess.run
        self.addCleanup(lambda: setattr(olm.subprocess, "run", real_run))
        calls = []

        class Done:
            def __init__(self, stdout):
                self.returncode = 0
                self.stdout = stdout
                self.stderr = ""

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            limit_idx = cmd.index("--limit") + 1
            limit = int(cmd[limit_idx])
            self.assertLessEqual(limit, 40)
            search = cmd[cmd.index("--search") + 1]
            if search == "merged:2026-12-08..2026-12-15":
                # Simulate a full page hitting PAGE_LIMIT so window splitting triggers.
                batch = [make_pr(number=i) for i in range(1, limit + 1)]
                return Done(json.dumps(batch))
            # Split halves return disjoint PRs under PAGE_LIMIT.
            if search.startswith("merged:2026-12-08"):
                return Done(json.dumps([make_pr(number=1), make_pr(number=101)]))
            return Done(json.dumps([make_pr(number=2), make_pr(number=102)]))

        olm.subprocess.run = fake_run
        prs, truncated = olm.fetch_merged_prs("o/busy", "2026-12-08", until_date="2026-12-15")
        first_search = calls[0][calls[0].index("--search") + 1]
        self.assertEqual(first_search, "merged:2026-12-08..2026-12-15")
        numbers = sorted(pr["number"] for pr in prs)
        self.assertIn(101, numbers)
        self.assertIn(102, numbers)
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertFalse(truncated)
        self.assertEqual(len(calls), 3)

    def test_fetch_merged_prs_marks_truncated_when_cap_or_indivisible_window_hit(self):
        real_run = olm.subprocess.run
        self.addCleanup(lambda: setattr(olm.subprocess, "run", real_run))

        class Done:
            def __init__(self, stdout):
                self.returncode = 0
                self.stdout = stdout
                self.stderr = ""

        # Case 1: indivisible / max-depth window keeps returning PAGE_LIMIT (same 40 PRs).
        def fake_always_full(cmd, **kwargs):
            limit = int(cmd[cmd.index("--limit") + 1])
            return Done(json.dumps([make_pr(number=i) for i in range(1, limit + 1)]))

        olm.subprocess.run = fake_always_full
        prs, truncated = olm.fetch_merged_prs("o/dense", "2026-12-15", until_date="2026-12-15")
        self.assertTrue(truncated)
        self.assertEqual(len(prs), 40)

        # Case 2: hitting MAX_PRS (201+ unique merges across split windows).
        counter = [0]

        def fake_over_max_prs(cmd, **kwargs):
            limit = int(cmd[cmd.index("--limit") + 1])
            start = counter[0] + 1
            counter[0] += limit
            return Done(json.dumps([make_pr(number=i) for i in range(start, start + limit)]))

        olm.subprocess.run = fake_over_max_prs
        prs2, truncated2 = olm.fetch_merged_prs("o/huge", "2026-12-08", until_date="2026-12-15")
        self.assertTrue(truncated2)
        self.assertEqual(len(prs2), olm.MAX_PRS)

        # Repo metric and Markdown output surface TRUNCATED clearly.
        row = olm.compute_repo_metrics("o/huge", prs2, 7, truncated=truncated2)
        self.assertTrue(row["truncated"])
        md = olm.format_markdown([row])
        self.assertIn("TRUNCATED", md)
        self.assertIn("o/huge", md)

        # Clean (non-truncated) repo sets truncated=False and emits no TRUNCATED warning.
        clean_row = olm.compute_repo_metrics("o/clean", [make_pr(number=1)], 7, truncated=False)
        self.assertFalse(clean_row["truncated"])
        self.assertNotIn("TRUNCATED", olm.format_markdown([clean_row]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
