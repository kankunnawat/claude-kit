#!/usr/bin/env python3
"""Read-only facts for the merge-agent skill.

Subcommands: doctor, queue, precheck. Each prints one JSON object on stdout.
On failure it prints {"error": ..., "next": ...} and exits 1.

Every call below is a read: `gh repo view`, `gh pr list`, `gh pr view`,
`gh api` GET requests and local file reads. The agent types any write itself,
so the merge guard sees it.
"""

import argparse
import base64
import fnmatch
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
SKILL_DIRS = (".claude/skills", ".agents/skills")
HELD_DIRS = {".claude", ".agents", ".github"}
HELD_BASENAMES = ("claude*.md", "agents*.md")

# Every subprocess call must fit one of these shapes. Anything else is refused before it runs.
READ_ONLY_GH = {("repo", "view"), ("pr", "list"), ("pr", "view")}
GH_API_FLAGS = {"--paginate", "--slurp", "--jq"}

# Workflow-run events that are the trunk's own CI: a push to the branch and the merge queue.
TRUNK_CI_EVENTS = {"push", "merge_group"}

# Prefix match on purpose: "Review" also finds "Reviewers", "Merge" finds "Merge lane".
GATE_HEADING = re.compile(r"\b(pr gate|close-out|integration and close-out|review|merge)", re.IGNORECASE)
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
CLOSE_OUT_LINE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*)?close-out:", re.IGNORECASE)
FENCE = re.compile(r"^\s*(```|~~~)")
IMPORT_LINE = re.compile(r"^@(\S+)\s*$")
DOC_PATH = re.compile(r"[`(]([A-Za-z0-9_.\-/]+\.md)[`)#]")
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
REVIEW_WORD = re.compile(r"\breview", re.IGNORECASE)
BACKTICK = re.compile(r"`([^`\s]+)`")
PATH_TOKEN = re.compile(r"^[A-Za-z0-9_.*][A-Za-z0-9_.\-/*]*$")
# A gate line that says what holds a PR: its backticked paths are held patterns.
HOLD_CONTEXT = re.compile(r"\b(held|holds?|exclud\w*|changes no|nothing under|no path)\b", re.IGNORECASE)
# 'the "infra and gates" list of `rules/routing.md`': the lines of that file that name the list hold their paths.
LIST_REF = re.compile(r'"([^"]+)" list (?:of|in) `([A-Za-z0-9_.\-/]+\.md)`', re.IGNORECASE)
HAND_OVER = re.compile(r"\bhands?\s+(?:over|off)\s+to\b", re.IGNORECASE)
SKILL_REF = re.compile(r"((?:\.agents|\.claude)/skills/[A-Za-z0-9_.\-]+)/SKILL\.md")
MERGE_WORD = re.compile(r"\bmerg", re.IGNORECASE)

CHECK_PASS = {"SUCCESS", "NEUTRAL", "SKIPPED"}
CHECK_FAIL = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"}


class Failure(Exception):
    def __init__(self, error, next_step):
        super().__init__(error)
        self.error = error
        self.next_step = next_step


# ---------------------------------------------------------------- pure parts


def is_path_pattern(token):
    return bool(PATH_TOKEN.match(token)) and any(char in token for char in "/*.")


def new_hit(file, heading, number):
    return {"file": file, "heading": heading, "line": number, "points_to": [], "held_patterns": [], "list_refs": []}


def add_gate_line(hit, line):
    """Fold one line of a gate section into its hit: files it points at, held patterns, named lists."""
    refs = [[name, os.path.normpath(path)] for name, path in LIST_REF.findall(line)]
    ref_files = {path for _, path in LIST_REF.findall(line)}
    paths = {os.path.normpath(path) for path in DOC_PATH.findall(line) if not path.startswith(("/", "~", ".."))}
    hit["points_to"] = sorted(set(hit["points_to"]) | paths)
    if HOLD_CONTEXT.search(line):
        tokens = {token for token in BACKTICK.findall(line) if is_path_pattern(token) and token not in ref_files}
        hit["held_patterns"] = sorted(set(hit["held_patterns"]) | tokens)
    for ref in refs:
        if ref not in hit["list_refs"]:
            hit["list_refs"].append(ref)


def indent(line):
    return len(line) - len(line.lstrip())


def find_gate_headings(text, file):
    """Gate headings and Close-out lines in one Markdown file, outside code fences.

    A Close-out bullet takes the more-indented lines under it. Each hit lists the Markdown
    files its section points at (they are part of the gate), the path patterns its hold lines
    name, and the named lists in other files that it holds.
    """
    found = []
    in_fence = False
    open_hit = None
    open_level = 0
    bullet_hit = None
    bullet_indent = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if bullet_hit is not None and not (line.strip() and indent(line) > bullet_indent):
            bullet_hit = None
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if open_hit is not None and level <= open_level:
                open_hit = None
            if GATE_HEADING.search(heading.group(2)):
                open_hit = new_hit(file, heading.group(2), number)
                open_level = level
                found.append(open_hit)
            continue
        if CLOSE_OUT_LINE.match(line):
            bullet_hit = new_hit(file, "Close-out:", number)
            bullet_indent = indent(line)
            found.append(bullet_hit)
            add_gate_line(bullet_hit, line)
        elif bullet_hit is not None:
            add_gate_line(bullet_hit, line)
        elif open_hit is not None:
            add_gate_line(open_hit, line)
    return found


def list_patterns(text, name):
    """Path patterns on the lines of one file that name the list."""
    lowered = name.lower()
    return sorted({
        token
        for line in text.splitlines()
        if lowered in line.lower()
        for token in BACKTICK.findall(line)
        if is_path_pattern(token)
    })


def held_patterns(gate_guide, read):
    """Every path pattern the gate guide holds. read(path) returns a file's text or None."""
    patterns = {pattern for hit in gate_guide for pattern in hit["held_patterns"]}
    texts = {}
    for hit in gate_guide:
        for name, path in hit["list_refs"]:
            if path not in texts:
                texts[path] = read(path) or ""
            patterns |= set(list_patterns(texts[path], name))
    return sorted(patterns)


def find_hand_over(text, file):
    """Lines, outside code fences, that hand merging over to a repo skill."""
    found = []
    in_fence = False
    for number, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence or not HAND_OVER.search(line):
            continue
        for skill in SKILL_REF.findall(line):
            found.append({"file": file, "line": number, "skill": skill, "text": line.strip()})
    return found


def review_rules_hint(texts, gate_guide):
    """True when no gate heading matched but the text still talks about review and merging."""
    if gate_guide:
        return False
    joined = "\n".join(texts)
    return bool(REVIEW_WORD.search(joined) and MERGE_WORD.search(joined))


def find_imports(text, file):
    """Repo-relative paths of `@path` imports in one file. Home and absolute paths are skipped."""
    base = os.path.dirname(file)
    paths = []
    for line in text.splitlines():
        match = IMPORT_LINE.match(line.strip())
        if not match:
            continue
        target = match.group(1)
        if target.startswith(("~", "/")) or "://" in target:
            continue
        path = os.path.normpath(os.path.join(base, target))
        if not path.startswith(".."):
            paths.append(path)
    return paths


def glob_regex(pattern):
    """A path glob as a regex: `**/` is any number of folders, `*` stays inside one."""
    out, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif pattern[index] == "*":
            out.append("[^/]*")
            index += 1
        else:
            out.append(re.escape(pattern[index]))
            index += 1
    return "".join(out)


def matches_pattern(path, pattern):
    """Case-insensitive: `dir/` and `dir/**` hold the folder, a glob matches the whole path, else the path or its folder."""
    path, pattern = path.lower(), pattern.lower()
    if pattern.endswith("/**"):
        pattern = pattern[:-2]
    if pattern.endswith("/"):
        if "*" in pattern:
            return re.match(glob_regex(pattern), path) is not None
        return path.startswith(pattern)
    if "*" in pattern:
        return re.fullmatch(glob_regex(pattern), path) is not None
    return path == pattern or path.startswith(pattern + "/")


def is_held_file(path, gate_files=(), patterns=()):
    """A changed file that holds the PR for the owner."""
    parts = path.lower().split("/")
    if any(part in HELD_DIRS for part in parts):
        return True
    if any(fnmatch.fnmatchcase(parts[-1], pattern) for pattern in HELD_BASENAMES):
        return True
    if any(matches_pattern(path, pattern) for pattern in patterns):
        return True
    return path.lower() in {gate_file.lower() for gate_file in gate_files}


def held_files(paths, gate_files=(), patterns=()):
    return sorted({path for path in paths if is_held_file(path, gate_files, patterns)})


def hold_labels(labels):
    return [label for label in labels if "flag" in label.lower() or "hold" in label.lower()]


def latest_runs(items):
    """Keep only the newest run of each named check run and each commit status context.

    A re-run, or a workflow that runs again when the PR body is edited, adds a run with the
    same name on the same commit, and only the newest one judges the commit, as in GitHub's
    required checks. Each workflow run is a new check suite, so check runs are keyed by
    (workflow_id, event, head_branch) (resolved from their suite), else workflowName, else
    (app.slug, check_suite.id), together with the name: re-runs of one workflow for the same
    trigger and branch deduplicate across suites, while different workflows sharing a job
    name, or one workflow run by another trigger or on another branch at the same commit,
    stay distinct. An unstarted run counts as the
    newest. Commit statuses with a context keep the newest state per context ordered by
    (updated_at, created_at, id), breaking ties by first-seen (GitHub returns newest-first).
    Unnamed check runs and contextless statuses pass through unchanged.
    """
    newest_runs = {}
    newest_statuses = {}
    rest = []
    for item in items:
        if "state" in item and "status" not in item:
            context = item.get("context")
            if not context:
                rest.append(item)
                continue
            updated = (
                item.get("updated_at")
                or item.get("updatedAt")
                or item.get("created_at")
                or item.get("createdAt")
                or ""
            )
            created = item.get("created_at") or item.get("createdAt") or ""
            item_id = item.get("id")
            rank = (updated, created, item_id if isinstance(item_id, int) else 0)
            if context not in newest_statuses or rank > newest_statuses[context][0]:
                newest_statuses[context] = (rank, item)
            continue
        name = item.get("name")
        if not name:
            rest.append(item)
            continue
        workflow = item.get("workflowName")
        if item.get("workflow_id") is not None:
            key = ("workflow_id", item["workflow_id"], item.get("event"), item.get("head_branch"), name)
        elif workflow:
            key = (workflow, None, name)
        else:
            app_slug = (item.get("app") or {}).get("slug") or ""
            suite_id = (item.get("check_suite") or {}).get("id")
            key = (app_slug, suite_id, name)
        started = item.get("startedAt") or item.get("started_at") or "~"
        item_id = item.get("id")
        rank = (started, item_id if isinstance(item_id, int) else 0)
        if key not in newest_runs or rank >= newest_runs[key][0]:
            newest_runs[key] = (rank, item)
    return [item for _, item in newest_runs.values()] + [item for _, item in newest_statuses.values()] + rest


def check_outcome(item):
    """pass, fail or pending for one check run or commit status."""
    if "state" in item and "status" not in item:
        state = (item.get("state") or "").upper()
        return "pass" if state == "SUCCESS" else "fail" if state in CHECK_FAIL else "pending"
    status = (item.get("status") or "").upper()
    conclusion = (item.get("conclusion") or "").upper()
    if status != "COMPLETED" or not conclusion:
        return "pending"
    if conclusion in CHECK_PASS:
        return "pass"
    if conclusion in CHECK_FAIL:
        return "fail"
    return "pending"


def summarize_checks(items):
    """Count pass, fail and pending over the newest check runs and the commit statuses."""
    counts = {"pass": 0, "fail": 0, "pending": 0}
    for item in latest_runs(items):
        counts[check_outcome(item)] += 1
    counts["total"] = counts["pass"] + counts["fail"] + counts["pending"]
    return counts


def failing_checks(items):
    """Sorted names of the newest check runs and commit statuses that fail."""
    return sorted(
        item.get("name") or item.get("context") or "(unnamed)"
        for item in latest_runs(items)
        if check_outcome(item) == "fail"
    )


def proceed_reasons(facts):
    """Reasons the agent may not go on with this PR. Empty means ok to proceed."""
    if facts["state"] == "MERGED":
        return ["already merged"]
    reasons = []
    if facts["state"] != "OPEN":
        reasons.append(f"not open: {facts['state']}")
    if not facts["author_is_you"] and not facts.get("author_approved"):
        reasons.append(f"not the author: opened by {facts['author']}")
    if facts["is_draft"]:
        reasons.append("draft")
    if facts["head_matches_reviewed"] is False:
        reasons.append("head moved since the reviewed commit")
    if facts["held_files"]:
        reasons.append("held files: " + ", ".join(facts["held_files"]))
    flagged = hold_labels(facts["labels"])
    if flagged:
        reasons.append("hold label: " + ", ".join(flagged))
    if facts["checks_on_head"]["fail"]:
        reasons.append(f"checks failing on head: {facts['checks_on_head']['fail']}")
    if facts["checks_on_head"]["pending"]:
        reasons.append(f"checks pending on head: {facts['checks_on_head']['pending']}")
    if facts["mergeable"] != "MERGEABLE":
        reasons.append(f"not mergeable: {facts['mergeable']}")
    return reasons


# ---------------------------------------------------------------- gh and git reads


def read_only_refusal(args):
    """Why this command is not a known read, or None when it is one."""
    if not args or args[0] != "gh" or len(args) < 3:
        return "only known gh reads may run"
    if tuple(args[1:3]) in READ_ONLY_GH:
        opens_browser = any(word in ("--web", "-w") or word.startswith("--web=") for word in args[3:])
        return "--web opens a browser" if opens_browser else None
    if args[1] != "api":
        return f"gh {args[1]} {args[2]} is not a known read"
    rest = list(args[2:])
    paths = []
    while rest:
        word = rest.pop(0)
        if word == "--jq":
            if not rest:
                return "--jq needs a value"
            rest.pop(0)
        elif word.startswith("-"):
            if word not in GH_API_FLAGS:
                return f"gh api flag {word} is not allowed: it may send a write"
        else:
            paths.append(word)
    if len(paths) != 1:
        return "gh api takes exactly one path"
    return "gh api graphql is not a known read" if paths[0].startswith("graphql") else None


def run(args):
    refusal = read_only_refusal(args)
    if refusal:
        raise Failure(f"refused to run {' '.join(args)}: {refusal}", "merge-agent.py only reads; type any write yourself")
    try:
        result = subprocess.run(args, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise Failure(f"{args[0]} is not installed", f"install {args[0]}, run `gh auth login`, then retry")
    return result


def gh_json(args, next_step):
    result = run(["gh", *args])
    if result.returncode != 0:
        raise Failure(f"gh {' '.join(args)} failed: {result.stderr.strip()}", next_step)
    return json.loads(result.stdout) if result.stdout.strip() else None


def gh_get(path, next_step, missing_ok=False):
    """GET one REST path. Returns None on HTTP 404 when missing_ok."""
    result = run(["gh", "api", path])
    if result.returncode != 0:
        if missing_ok and ("HTTP 404" in result.stderr or "Not Found" in result.stderr):
            return None
        raise Failure(f"gh api {path} failed: {result.stderr.strip()}", next_step)
    return json.loads(result.stdout)


def gh_get_pages(path, next_step):
    """GET every page of a REST list. Returns one flat list."""
    result = run(["gh", "api", "--paginate", "--slurp", path])
    if result.returncode != 0:
        raise Failure(f"gh api {path} failed: {result.stderr.strip()}", next_step)
    pages = json.loads(result.stdout)
    items = []
    for page in pages:
        items.extend(page if isinstance(page, list) else [page])
    return items


def resolve_repo(repo):
    args = ["repo", "view", *([repo] if repo else []), "--json", "nameWithOwner,defaultBranchRef"]
    data = gh_json(args, "run inside a GitHub checkout or pass --repo owner/name, and check `gh auth status`")
    return data["nameWithOwner"], data["defaultBranchRef"]["name"]


def resolve_login(author):
    if author:
        return author
    result = run(["gh", "api", "user", "--jq", ".login"])
    if result.returncode != 0 or not result.stdout.strip():
        raise Failure("cannot read your GitHub login", "run `gh auth login` or pass --author LOGIN")
    return result.stdout.strip()


def remote_text(repo, branch, path):
    """One file from the remote branch, or None when it is absent."""
    quoted = urllib.parse.quote(path)
    ref = urllib.parse.quote(branch, safe="")
    data = gh_get(f"repos/{repo}/contents/{quoted}?ref={ref}", "check `gh auth status` and access to the repo", missing_ok=True)
    if not isinstance(data, dict) or data.get("type") != "file" or not data.get("content"):
        return None
    return base64.b64decode(data["content"]).decode("utf-8", errors="replace")


def remote_dir_names(repo, branch, path):
    ref = urllib.parse.quote(branch, safe="")
    data = gh_get(f"repos/{repo}/contents/{path}?ref={ref}", "check `gh auth status` and access to the repo", missing_ok=True)
    if not isinstance(data, list):
        return []
    return [entry["name"] for entry in data]


def guardrails_lines(repo, text):
    """Lines of the guardrails text that name this exact repo. A longer name does not match."""
    name = re.compile(r"(?<![\w.\-/])" + re.escape(repo) + r"(?![\w\-/]|\.\w)", re.IGNORECASE)
    return [
        {"line": number, "text": line.strip()}
        for number, line in enumerate(text.splitlines(), start=1)
        if name.search(line)
    ]


def guardrails_for(repo):
    """(named, lines). A hit is a hint: read the whole rule around each line for its limits."""
    path = Path(os.environ.get("HOME", "")) / ".claude/rules/agent-guardrails.md"
    if not path.is_file():
        return "unknown", []
    lines = guardrails_lines(repo, path.read_text(encoding="utf-8", errors="replace"))
    return bool(lines), lines


# ---------------------------------------------------------------- subcommands


def discover(repo, branch):
    """Read the instruction files from the remote branch and find the gate guide."""
    texts = {}
    seen = list(INSTRUCTION_FILES)
    for name in INSTRUCTION_FILES:
        text = remote_text(repo, branch, name)
        if text is not None:
            texts[name] = text
    for name in list(texts):
        for imported in find_imports(texts[name], name):
            if imported not in seen:
                seen.append(imported)
                text = remote_text(repo, branch, imported)
                if text is not None:
                    texts[imported] = text
    gate_guide = [hit for name, text in texts.items() for hit in find_gate_headings(text, name)]
    return texts, gate_guide


def guide_patterns(repo, branch, texts, gate_guide):
    return held_patterns(gate_guide, lambda path: texts.get(path) or remote_text(repo, branch, path))


def doctor(args):
    repo, branch = resolve_repo(args.repo)
    texts, gate_guide = discover(repo, branch)
    verification = [
        f"{directory}/{name}"
        for directory in SKILL_DIRS
        for name in remote_dir_names(repo, branch, directory)
        if "verif" in name.lower()
    ]
    named, lines = guardrails_for(repo)
    return {
        "repo": repo,
        "default_branch": branch,
        "default_branch_ci": default_branch_ci(repo, branch),
        "instruction_files_read": sorted(texts),
        "gate_guide": gate_guide,
        "gate_files": gate_files(gate_guide),
        "held_patterns": guide_patterns(repo, branch, texts, gate_guide),
        "hand_over": [hit for name, text in texts.items() for hit in find_hand_over(text, name)],
        "review_rules_hint": review_rules_hint(list(texts.values()), gate_guide),
        "verification_skill": verification,
        "guardrails_name_repo": named,
        "guardrails_lines": lines,
        "guard_present": (Path(os.environ.get("HOME", "")) / ".claude/hooks/no-merge-guard.py").is_file(),
    }


def changed_files(repo, number):
    """Every changed path of a PR, old names of renamed files included."""
    files = gh_get_pages(f"repos/{repo}/pulls/{number}/files?per_page=100", "check the PR number and `gh auth status`")
    paths = set()
    for entry in files:
        paths.add(entry["filename"])
        if entry.get("previous_filename"):
            paths.add(entry["previous_filename"])
    return sorted(paths)


def gate_files(gate_guide):
    return sorted({path for hit in gate_guide for path in (hit["file"], *hit.get("points_to", []))})


def queue(args):
    repo, branch = resolve_repo(args.repo)
    login = resolve_login(None)
    texts, gate_guide = discover(repo, branch)
    patterns = guide_patterns(repo, branch, texts, gate_guide)
    fields = "number,title,headRefOid,baseRefName,isDraft,labels,mergeable,statusCheckRollup,author,createdAt"
    prs = gh_json(
        ["pr", "list", "--repo", repo, "--author", login, "--state", "open", "--limit", "500", "--json", fields],
        "check `gh auth status` and access to the repo",
    )
    mine = sorted((pr for pr in prs if pr["author"]["login"].lower() == login.lower()), key=lambda pr: pr["createdAt"])
    rows = []
    for pr in mine:
        labels = [label["name"] for label in pr["labels"]]
        held = held_files(changed_files(repo, pr["number"]), gate_files(gate_guide), patterns)
        reasons = []
        if pr["isDraft"]:
            reasons.append("draft")
        if held:
            reasons.append("held files: " + ", ".join(held))
        flagged = hold_labels(labels)
        if flagged:
            reasons.append("hold label: " + ", ".join(flagged))
        rows.append({
            "number": pr["number"],
            "title": pr["title"],
            "head": pr["headRefOid"],
            "base": pr["baseRefName"],
            "isDraft": pr["isDraft"],
            "labels": labels,
            "mergeable": pr["mergeable"],
            "checks": summarize_checks(pr["statusCheckRollup"] or []),
            "held_files": held,
            "hold_reasons": reasons,
        })
    return {
        "repo": repo,
        "default_branch": branch,
        "default_branch_ci": default_branch_ci(repo, branch),
        "author": login,
        "open_prs": rows,
    }


def check_items(repo, head, events=None):
    """Check runs and paginated commit statuses reported for this exact commit.

    With events, a GitHub Actions check run counts only when its workflow run was started by
    one of those events. Check runs from other apps and commit statuses always count.
    """
    runs = gh_get_pages(f"repos/{repo}/commits/{head}/check-runs?per_page=100", "check `gh auth status`")
    workflow_runs = gh_get_pages(f"repos/{repo}/actions/runs?head_sha={head}&per_page=100", "check `gh auth status`")
    run_of_suite = {
        wf_run.get("check_suite_id"): wf_run
        for page in workflow_runs
        for wf_run in page.get("workflow_runs", [])
        if wf_run.get("check_suite_id") is not None
    }
    items = []
    for page in runs:
        for run_ in page.get("check_runs", []):
            wf_run = run_of_suite.get((run_.get("check_suite") or {}).get("id"))
            if wf_run is None:
                items.append(run_)
            elif events is None or wf_run.get("event") in events:
                items.append({
                    **run_,
                    "workflow_id": wf_run.get("workflow_id"),
                    "event": wf_run.get("event"),
                    "head_branch": wf_run.get("head_branch"),
                })
    statuses = gh_get_pages(f"repos/{repo}/commits/{head}/statuses?per_page=100", "check `gh auth status`")
    items.extend(
        {
            "state": entry.get("state"),
            "context": entry.get("context"),
            "updated_at": entry.get("updated_at"),
            "created_at": entry.get("created_at"),
            "id": entry.get("id"),
        }
        for entry in statuses
    )
    return items


def count_checks(items):
    counts = summarize_checks(items)
    counts["ran"] = counts["total"] > 0
    return counts


def checks_on_head(repo, head):
    """Counts over every check run and commit status on this commit, whatever started it."""
    return count_checks(check_items(repo, head))


def default_branch_ci(repo, branch):
    """Trunk CI on the tip of the remote default branch, with the names of failing checks.

    Only Actions runs started by TRUNK_CI_EVENTS count, so Dependabot updates, comment-triggered
    reruns, dispatches and deploy monitors on the tip do not turn trunk red.
    Returns None only when GitHub answers 404 for the branch. Any other API error raises Failure.
    """
    ref = urllib.parse.quote(branch, safe="")
    data = gh_get(f"repos/{repo}/branches/{ref}", "check `gh auth status` and access to the repo", missing_ok=True)
    sha = (data.get("commit") or {}).get("sha") if isinstance(data, dict) else None
    if not sha:
        return None
    items = check_items(repo, sha, events=TRUNK_CI_EVENTS)
    return {"branch": branch, "sha": sha, **count_checks(items), "failing": failing_checks(items)}


def precheck(args):
    if args.reviewed_head and not FULL_SHA.match(args.reviewed_head):
        raise Failure("--reviewed-head must be the full 40-character commit SHA", "copy the full SHA from the verdict")
    repo, branch = resolve_repo(args.repo)
    login = resolve_login(None)
    texts, gate_guide = discover(repo, branch)
    patterns = guide_patterns(repo, branch, texts, gate_guide)
    pr = gh_json(
        ["pr", "view", str(args.pr), "--repo", repo, "--json", "number,state,author,headRefOid,isDraft,mergeable,baseRefName,labels"],
        "check the PR number and `gh auth status`",
    )
    head = pr["headRefOid"]
    facts = {
        "repo": repo,
        "number": pr["number"],
        "state": pr["state"],
        "author": pr["author"]["login"],
        "author_is_you": pr["author"]["login"].lower() == login.lower(),
        "author_approved": bool(args.approved_author) and pr["author"]["login"].lower() == args.approved_author.lower(),
        "head": head,
        "head_matches_reviewed": None if not args.reviewed_head else head == args.reviewed_head,
        "is_draft": pr["isDraft"],
        "mergeable": pr["mergeable"],
        "base": pr["baseRefName"],
        "base_is_default": pr["baseRefName"] == branch,
        "checks_on_head": checks_on_head(repo, head),
        "held_files": held_files(changed_files(repo, pr["number"]), gate_files(gate_guide), patterns),
        "labels": [label["name"] for label in pr["labels"]],
    }
    reasons = proceed_reasons(facts)
    facts["ok_to_proceed"] = not reasons
    facts["reasons"] = reasons
    facts["warnings"] = [] if facts["checks_on_head"]["ran"] else ["no checks ran on this head: proceed only if the guide needs none"]
    return facts


# ---------------------------------------------------------------- entry point


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure(f"bad arguments: {message}", "run merge-agent.py --help for usage")


def build_parser():
    parser = JsonParser(prog="merge-agent.py", description="Read-only facts for the merge-agent skill.")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=JsonParser)

    p_doctor = sub.add_parser("doctor", help="find the repo's gate guide and verification skill")
    p_doctor.add_argument("--repo", help="owner/name; default is the current checkout's repo")
    p_doctor.set_defaults(handler=doctor)

    p_queue = sub.add_parser("queue", help="list your open PRs, oldest first")
    p_queue.add_argument("--repo", help="owner/name; default is the current checkout's repo")
    p_queue.set_defaults(handler=queue)

    p_pre = sub.add_parser("precheck", help="check one PR before review and before merge")
    p_pre.add_argument("pr", type=int, help="PR number")
    p_pre.add_argument("--repo", help="owner/name; default is the current checkout's repo")
    p_pre.add_argument("--reviewed-head", help="full SHA the review read")
    p_pre.add_argument("--approved-author", help="login of another author whose PR the owner approved by number")
    p_pre.set_defaults(handler=precheck)
    return parser


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
        output = args.handler(args)
    except Failure as failure:
        print(json.dumps({"error": failure.error, "next": failure.next_step}, indent=2))
        return 1
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
