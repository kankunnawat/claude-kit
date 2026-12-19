#!/usr/bin/env python3
"""Read-only outer-loop weekly retro metrics for the cos skill.

Computes per-repo merge throughput, escaped defects (reverts, hotfixes, dev-red,
fix-forward), review round percentiles (p50/p95), and unflagged/zero-human share
from merged PR metadata via read-only `gh pr list` calls.
"""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

PR_JSON_FIELDS = "number,title,headRefName,mergedAt,labels,author,commits,comments,reviews"
# Keep each GraphQL page <= 40 PRs so nested commits/authors stays under GitHub's 500,000-node cap.
PAGE_LIMIT = 40
MAX_PRS = 200
MAX_SPLIT_DEPTH = 12
MAX_FETCH_CALLS = 32

SHARED_LOGIN_CAVEAT = (
    "Shared-login caveat: zero-human share is estimated from flag/hold labels and explicit "
    "owner-approval markers only, because agents share the owner's GitHub login."
)

FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
TABLE_DIVIDER_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
HOLD_STATE_RE = re.compile(r"^(?:(?:on\s+)?hold|paused|inactive|retired|archived)\b", re.IGNORECASE)
REPO_SLUG_RE = re.compile(
    r"(?<![A-Za-z0-9_./~-])"
    r"([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]*[A-Za-z0-9_-])"
    r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_-])"
)

DOCS_PREFIX_RE = re.compile(r"^\s*docs(?:\([^)]*\))?:", re.IGNORECASE)
REVERT_TITLE_RE = re.compile(r"^\s*revert(?:\s|[:(\"]|$)", re.IGNORECASE)
REVERT_BRANCH_RE = re.compile(r"^revert[/-]", re.IGNORECASE)
HOTFIX_BRANCH_RE = re.compile(r"^hotfix[/-]", re.IGNORECASE)
HOTFIX_TITLE_RE = re.compile(
    r"^\s*(?:\[hotfix\]|hotfix(?:\s|[:(]|$)|fix\([^)]*hotfix[^)]*\):|fix:\s*hotfix\b)",
    re.IGNORECASE,
)
DEV_RED_BRANCH_RE = re.compile(r"(?:^|[/-])(?:dev|trunk|main)-red(?:$|[/-])", re.IGNORECASE)
DEV_RED_TITLE_RE = re.compile(r"\b(?:(?:dev|trunk|main)[\s-]+red|unbreak\s+(?:dev|trunk|main))\b", re.IGNORECASE)
FIX_FORWARD_BRANCH_RE = re.compile(r"(?:^|[/-])(?:fix-forward|follow-?up-fix)(?:$|[/-])", re.IGNORECASE)
FIX_FORWARD_TITLE_RE = re.compile(r"\b(?:fix[\s-]forward|follow[\s-]?up\s+fix)\b", re.IGNORECASE)

VERDICT_COMMENT_RE = re.compile(
    r"\b(?:[A-Z0-9]+-(?:REVIEW|GATE)|GATE-REVIEW|VERDICT|Proof)\s*:\s*"
    r"(?:PASS|CONCERN|BLOCK|NOT YET|FAIL|CHANGES_REQUESTED)\b"
    r"|^Round\s+\d+\s*:",
    re.IGNORECASE | re.MULTILINE,
)
BASE_MERGE_RE = re.compile(r"^Merge (?:remote-tracking )?branch\b", re.IGNORECASE)
MERGE_APPROVAL_LINE_RE = re.compile(
    r"(?m)^[ \t]*(?:merge|release)[ \t]+(?:([A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?))?#(\d+)[ \t\r]*$",
    re.IGNORECASE,
)
APPROVE_MERGE_BUTTON_RE = re.compile(
    r"\bApprove merge #(\d+)\b",
    re.IGNORECASE,
)
OWNER_APPROVAL_TEXT_RE = re.compile(
    r"\b(?:owner-approved|approved by (?:the )?owner)\b",
    re.IGNORECASE,
)
PR_REF_RE = re.compile(
    r"(?:([A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?))?#(\d+)\b",
)


class MetricsError(Exception):
    """Raised on invalid input or failed read-only gh calls."""


def split_table_row(line):
    stripped = line.strip()
    if "|" not in stripped:
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def parse_roster_repos(markdown_text):
    """Extract unique owner/repo slugs from active (non-hold) rows of a cos/roster.md table."""
    lines = markdown_text.splitlines()
    repos = []
    seen = set()
    in_fence = False
    index = 0
    while index < len(lines):
        line = lines[index]
        if FENCE_RE.match(line):
            in_fence = not in_fence
            index += 1
            continue
        if in_fence:
            index += 1
            continue
        header = split_table_row(line)
        if header and index + 1 < len(lines) and TABLE_DIVIDER_RE.match(lines[index + 1]):
            lowered = [cell.lower() for cell in header]
            if "repo" in lowered and "state" in lowered:
                repo_col = lowered.index("repo")
                state_col = lowered.index("state")
                index += 2
                while index < len(lines):
                    row = split_table_row(lines[index])
                    if not row or len(row) <= max(repo_col, state_col):
                        break
                    state_clean = row[state_col].strip("`*_ \t")
                    if not HOLD_STATE_RE.match(state_clean):
                        for slug in REPO_SLUG_RE.findall(row[repo_col]):
                            if slug not in seen:
                                seen.add(slug)
                                repos.append(slug)
                    index += 1
                continue
        index += 1
    return repos


def classify_escape(pr):
    """Classify a merged PR as an escaped defect category or None."""
    title = (pr.get("title") or "").strip()
    branch = (pr.get("headRefName") or "").strip()
    if REVERT_TITLE_RE.match(title) or REVERT_BRANCH_RE.match(branch):
        return "revert"
    if HOTFIX_BRANCH_RE.match(branch) or HOTFIX_TITLE_RE.match(title):
        return "hotfix"
    is_docs = bool(DOCS_PREFIX_RE.match(title)) or branch.lower().startswith("docs/")
    if not is_docs:
        if DEV_RED_BRANCH_RE.search(branch) or DEV_RED_TITLE_RE.search(title):
            return "dev-red"
        if FIX_FORWARD_BRANCH_RE.search(branch) or FIX_FORWARD_TITLE_RE.search(title):
            return "fix-forward"
    return None


def parse_iso(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def estimate_review_rounds(pr):
    """Estimate post-first-review fix/re-review rounds (0 = clean first pass, None = insufficient data)."""
    review_times = []
    for review in pr.get("reviews") or []:
        if (review.get("state") or "").upper() == "PENDING":
            continue
        ts = parse_iso(review.get("submittedAt") or review.get("createdAt"))
        if ts is not None:
            review_times.append(ts)
    for comment in pr.get("comments") or []:
        body = comment.get("body") or ""
        if not VERDICT_COMMENT_RE.search(body):
            continue
        ts = parse_iso(comment.get("createdAt"))
        if ts is not None:
            review_times.append(ts)

    if not review_times:
        return None

    review_times.sort()

    commit_times = []
    for commit in pr.get("commits") or []:
        headline = (commit.get("messageHeadline") or "").strip()
        if BASE_MERGE_RE.match(headline):
            continue
        ts = parse_iso(commit.get("committedDate") or commit.get("authoredDate"))
        if ts is not None:
            commit_times.append(ts)

    if not commit_times:
        return None

    # Count distinct inter-review / post-review intervals that contain at least one non-merge commit.
    # Multiple reviews/verdicts with zero intervening commits (for example a fresh review plus an
    # independent gate verdict on the same unchanged head) count as 0 fix rounds.
    fix_rounds = 0
    for idx, start in enumerate(review_times):
        end = review_times[idx + 1] if idx + 1 < len(review_times) else None
        has_fix = any(ts > start and (end is None or ts <= end) for ts in commit_times)
        if has_fix:
            fix_rounds += 1

    return fix_rounds


def _matches_owner_approval(body, pr_number=None, repo=None):
    """Return True when body carries an owner-approval marker scoped to this repo and PR."""
    try:
        expected_num = int(pr_number) if pr_number is not None else None
    except (TypeError, ValueError):
        expected_num = None
    allowed_repos = set()
    if repo:
        allowed_repos.add(repo.lower())
        allowed_repos.add(repo.split("/")[-1].lower())
    for line in body.splitlines():
        if not OWNER_APPROVAL_TEXT_RE.search(line):
            continue
        refs = PR_REF_RE.findall(line)
        if not refs:
            return True
        if expected_num is None:
            continue
        matched_this = False
        has_foreign_ref = False
        for ref_repo, ref_num_str in refs:
            ref_num = int(ref_num_str)
            repo_ok = (not ref_repo) or (ref_repo.lower() in allowed_repos)
            if ref_num == expected_num and repo_ok:
                matched_this = True
            else:
                has_foreign_ref = True
        if matched_this and not has_foreign_ref:
            return True
    if expected_num is None:
        return False
    for match in APPROVE_MERGE_BUTTON_RE.finditer(body):
        if int(match.group(1)) == expected_num:
            return True
    for match in MERGE_APPROVAL_LINE_RE.finditer(body):
        target_repo, target_num = match.group(1), int(match.group(2))
        if target_num != expected_num:
            continue
        if target_repo is None or target_repo.lower() in allowed_repos:
            return True
    return False


def is_flagged_or_held(pr, repo=None):
    """Return True when a PR carries a flag/hold label or an explicit owner-approval marker."""
    for label in pr.get("labels") or []:
        name = label.get("name", "") if isinstance(label, dict) else str(label)
        lowered = name.lower()
        if "flag" in lowered or "hold" in lowered:
            return True
    pr_number = pr.get("number")
    for item in [*(pr.get("comments") or []), *(pr.get("reviews") or [])]:
        body = item.get("body") or ""
        if _matches_owner_approval(body, pr_number=pr_number, repo=repo):
            return True
    return False


def summarize_human_touch(prs, repo=None):
    """Return (flagged_count, zero_human_share) across a list of PRs."""
    total = len(prs)
    flagged = sum(1 for pr in prs if is_flagged_or_held(pr, repo=repo))
    if total == 0:
        return 0, None
    return flagged, round((total - flagged) / total, 4)


def percentile(values, p):
    """Compute linear-interpolated percentile p (0..100), or None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    pos = (p / 100.0) * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    result = ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)
    return round(result, 2)


def compute_repo_metrics(repo, prs, days, truncated=False):
    """Compute outer-loop weekly retro metrics for one repository."""
    merged_count = len(prs)
    escapes = []
    by_category = {"revert": 0, "hotfix": 0, "dev-red": 0, "fix-forward": 0}
    rounds = []

    for pr in prs:
        category = classify_escape(pr)
        if category is not None:
            by_category[category] += 1
            escapes.append({
                "number": pr.get("number"),
                "title": (pr.get("title") or "").strip(),
                "category": category,
            })
        est = estimate_review_rounds(pr)
        if est is not None:
            rounds.append(est)

    escape_count = len(escapes)
    escapes_per_50 = round(escape_count * 50.0 / merged_count, 2) if merged_count else None
    flagged_count, zero_human_share = summarize_human_touch(prs, repo=repo)

    return {
        "repo": repo,
        "days": days,
        "merged_count": merged_count,
        "truncated": bool(truncated),
        "escape_count": escape_count,
        "escapes_by_category": by_category,
        "escapes_per_50_merges": escapes_per_50,
        "escapes": escapes,
        "review_rounds_sampled": len(rounds),
        "review_rounds_p50": percentile(rounds, 50),
        "review_rounds_p95": percentile(rounds, 95),
        "flagged_count": flagged_count,
        "zero_human_share": zero_human_share,
        "shared_login_caveat": SHARED_LOGIN_CAVEAT,
    }


def _fmt_num(value):
    return "n/a" if value is None else str(value)


def _fmt_pct(value):
    return "n/a" if value is None else f"{value * 100:.1f}%"


def format_markdown(rows):
    """Render repo metric rows as a concise Markdown summary table."""
    if not rows:
        return f"No active repositories to report.\n\nNote: {SHARED_LOGIN_CAVEAT}\n"

    lines = [
        "| Repo | Merged | Escapes | Escapes / 50 | Review rounds (p50 / p95) | Flagged | Zero-human share |",
        "|---|---:|---:|---:|---|---:|---:|",
    ]
    all_escapes = []
    truncated_repos = []
    for row in rows:
        p50 = _fmt_num(row["review_rounds_p50"])
        p95 = _fmt_num(row["review_rounds_p95"])
        rounds_text = f"{p50} / {p95}" if row["review_rounds_sampled"] else "n/a"
        merged_text = f"{row['merged_count']} (TRUNCATED)" if row.get("truncated") else str(row["merged_count"])
        if row.get("truncated"):
            truncated_repos.append(row["repo"])
        lines.append(
            f"| {row['repo']} | {merged_text} | {row['escape_count']} "
            f"| {_fmt_num(row['escapes_per_50_merges'])} | {rounds_text} "
            f"| {row['flagged_count']} | {_fmt_pct(row['zero_human_share'])} |"
        )
        for esc in row["escapes"]:
            all_escapes.append((row["repo"], esc))

    if truncated_repos:
        lines.append("")
        lines.append(
            f"WARNING: TRUNCATED results for {', '.join(truncated_repos)} — "
            "hit fetch cap or indivisible window limit; counts and shares are incomplete."
        )

    if all_escapes:
        lines.append("")
        lines.append("Escaped defects to route (eval case, 1-line rule, or deterministic gate):")
        for repo, esc in all_escapes:
            lines.append(f"- {repo}#{esc['number']} [{esc['category']}]: {esc['title']}")

    lines.append("")
    lines.append(f"Note: {SHARED_LOGIN_CAVEAT}")
    return "\n".join(lines) + "\n"


def read_only_refusal(args):
    """Ensure only read-only `gh pr list` commands without --web may run."""
    if not args or len(args) < 3 or tuple(args[:3]) != ("gh", "pr", "list"):
        return "only `gh pr list` reads may run"
    if any(word in ("--web", "-w") or word.startswith("--web=") for word in args[3:]):
        return "--web opens a browser"
    return None


def _run_pr_list(repo, search_query, limit=PAGE_LIMIT):
    cmd = [
        "gh", "pr", "list",
        "--repo", repo,
        "--state", "merged",
        "--search", search_query,
        "--limit", str(limit),
        "--json", PR_JSON_FIELDS,
    ]
    refusal = read_only_refusal(cmd)
    if refusal:
        raise MetricsError(f"refused command: {refusal}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise MetricsError("gh is not installed") from exc
    if result.returncode != 0:
        raise MetricsError(f"gh pr list failed for {repo}: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else []


def _fmt_search_ts(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_merged_prs(repo, since_date, until_date=None):
    """Fetch up to MAX_PRS merged PRs in since_date..until_date (YYYY-MM-DD) using read-only gh CLI.

    Returns (prs, truncated) where truncated is True whenever the result may be incomplete
    (hit MAX_PRS, indivisible window returned >= PAGE_LIMIT, or split/request cap reached).
    """
    resolved_until = until_date or datetime.now(timezone.utc).date().isoformat()
    first_batch = _run_pr_list(repo, f"merged:{since_date}..{resolved_until}", limit=PAGE_LIMIT)
    if len(first_batch) < PAGE_LIMIT:
        return first_batch, False

    seen = {}
    truncated = False
    for pr in first_batch:
        num = pr.get("number")
        if num is None or num in seen:
            continue
        if len(seen) >= MAX_PRS:
            truncated = True
            continue
        seen[num] = pr

    start_dt = datetime.fromisoformat(f"{since_date}T00:00:00+00:00")
    end_dt = datetime.fromisoformat(f"{resolved_until}T23:59:59+00:00")
    total_span = (end_dt - start_dt).total_seconds()
    if total_span <= 60:
        return list(seen.values()), True

    # Binary-split busy date windows so every page stays under GitHub's GraphQL node cap.
    mid_dt = start_dt + timedelta(seconds=int(total_span // 2))
    windows = [(mid_dt, end_dt, 1), (start_dt, mid_dt, 1)]
    calls = 1
    while windows and len(seen) < MAX_PRS and calls < MAX_FETCH_CALLS:
        win_start, win_end, depth = windows.pop(0)
        calls += 1
        batch = _run_pr_list(
            repo,
            f"merged:{_fmt_search_ts(win_start)}..{_fmt_search_ts(win_end)}",
            limit=PAGE_LIMIT,
        )
        for pr in batch:
            num = pr.get("number")
            if num is None or num in seen:
                continue
            if len(seen) >= MAX_PRS:
                truncated = True
                continue
            seen[num] = pr
        if len(batch) >= PAGE_LIMIT:
            span = (win_end - win_start).total_seconds()
            if depth < MAX_SPLIT_DEPTH and span > 60:
                half = win_start + timedelta(seconds=int(span // 2))
                windows.insert(0, (win_start, half, depth + 1))
                windows.insert(0, (half, win_end, depth + 1))
            else:
                truncated = True

    if windows:
        truncated = True

    return list(seen.values()), truncated


def build_parser():
    parser = argparse.ArgumentParser(
        prog="outer_loop_metrics.py",
        description="Read-only outer-loop weekly retro metrics from merged PRs.",
    )
    parser.add_argument("--repo", action="append", default=[], help="GitHub repo (owner/name); repeatable")
    parser.add_argument("--roster", action="append", default=[], help="Path to cos/roster.md; repeatable")
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days (default: 7)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    return parser


def resolve_repos(cli_repos, roster_paths):
    repos = []
    seen = set()
    for repo in cli_repos:
        if repo not in seen:
            seen.add(repo)
            repos.append(repo)
    for roster_path in roster_paths:
        path = Path(roster_path)
        if not path.is_file():
            raise MetricsError(f"roster file not found: {roster_path}")
        for repo in parse_roster_repos(path.read_text(encoding="utf-8")):
            if repo not in seen:
                seen.add(repo)
                repos.append(repo)
    return repos


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.days < 1:
        print("error: --days must be at least 1", file=sys.stderr)
        return 2
    if not args.repo and not args.roster:
        print("error: pass at least one --repo or --roster", file=sys.stderr)
        return 2

    try:
        repos = resolve_repos(args.repo, args.roster)
        today_env = os.environ.get("OUTER_LOOP_TODAY")
        today = date.fromisoformat(today_env) if today_env else datetime.now(timezone.utc).date()
        # merged:since..until includes both ends, so --days N covers N calendar dates ending today.
        since_date = (today - timedelta(days=args.days - 1)).isoformat()
        until_date = today.isoformat()
        rows = []
        for repo in repos:
            prs, truncated = fetch_merged_prs(repo, since_date, until_date=until_date)
            rows.append(compute_repo_metrics(repo, prs, args.days, truncated=truncated))
    except (MetricsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        payload = {
            "days": args.days,
            "since": since_date,
            "until": until_date,
            "shared_login_caveat": SHARED_LOGIN_CAVEAT,
            "repos": rows,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_markdown(rows), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
