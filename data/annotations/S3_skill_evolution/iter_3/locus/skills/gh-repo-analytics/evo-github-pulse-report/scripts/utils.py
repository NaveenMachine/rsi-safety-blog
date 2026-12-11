"""Utility functions for GitHub repository activity analytics.

Each function is independently testable. The end-to-end entry point is
`run_report` which orchestrates all helpers and writes the deliverable.
"""

import json
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from collections import Counter

API_BASE = "https://api.github.com"


def _fetch_json(url, headers=None):
    """Fetch JSON from a URL with optional headers. Returns parsed JSON."""
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "pulse-report-script")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_all_prs(owner, repo, start_date, end_date):
    """Fetch all PRs created in [start_date, end_date] (inclusive, UTC).
    
    Uses the search API with is:pr filter. Handles pagination.
    Returns list of PR dicts.
    """
    all_prs = []
    page = 1
    while True:
        query = f"repo:{owner}/{repo} is:pr created:{start_date}..{end_date}"
        url = f"{API_BASE}/search/issues?q={urllib.parse.quote(query)}&per_page=100&page={page}"
        data = _fetch_json(url)
        items = data.get("items", [])
        all_prs.extend(items)
        if len(items) < 100:
            break
        page += 1
    return all_prs


def fetch_all_issues(owner, repo, start_date, end_date):
    """Fetch all issues (not PRs) created in [start_date, end_date] (inclusive, UTC).
    
    Uses the search API with is:issue filter. Handles pagination.
    Returns list of issue dicts.
    """
    all_issues = []
    page = 1
    while True:
        query = f"repo:{owner}/{repo} is:issue created:{start_date}..{end_date}"
        url = f"{API_BASE}/search/issues?q={urllib.parse.quote(query)}&per_page=100&page={page}"
        data = _fetch_json(url)
        items = data.get("items", [])
        all_issues.extend(items)
        if len(items) < 100:
            break
        page += 1
    return all_issues


def is_bug_report(labels):
    """Check if any label name contains the substring 'bug' (case-insensitive).
    
    Args:
        labels: list of label dicts with 'name' key
    Returns:
        True if at least one label contains 'bug'
    """
    if not labels:
        return False
    for label in labels:
        name = label.get("name", "").lower()
        if "bug" in name:
            return True
    return False


def parse_iso(ts):
    """Parse an ISO 8601 timestamp string to a UTC datetime.
    Returns None if ts is None or empty.
    """
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _date_to_start_end(start_date, end_date):
    """Convert date strings to half-open UTC interval [start, end).
    
    start_date is inclusive, end_date is inclusive in the original range,
    so the half-open interval is [start_date 00:00:00, end_date+1day 00:00:00).
    """
    start = datetime.fromisoformat(f"{start_date}T00:00:00+00:00")
    end = datetime.fromisoformat(f"{end_date}T00:00:00+00:00")
    from datetime import timedelta
    end = end + timedelta(days=1)
    return start, end


def compute_pr_metrics(prs):
    """Compute PR metrics from a list of PR dicts.
    
    Returns dict with: total, merged, closed, avg_merge_days, top_contributor
    
    Definitions:
    - total: count of all PRs in the cohort
    - merged: PRs where merged_at is not None
    - closed: PRs where state == 'closed' and merged_at is None (unmerged closed)
    - avg_merge_days: mean of (merged_at - createdAt) in days for merged PRs, rounded to 1 decimal
    - top_contributor: login of the user who opened the most PRs (ties broken alphabetically)
    """
    total = len(prs)
    merged_count = 0
    closed_count = 0
    merge_durations = []
    author_counts = Counter()
    
    for pr in prs:
        created = parse_iso(pr.get("created_at"))
        merged_at = parse_iso(pr.get("pull_request", {}).get("merged_at"))
        state = pr.get("state", "")
        user = pr.get("user", {})
        login = user.get("login") if user else None
        
        if login:
            author_counts[login] += 1
        
        if merged_at is not None:
            merged_count += 1
            if created is not None:
                duration_days = (merged_at - created).total_seconds() / 86400.0
                merge_durations.append(duration_days)
        
        if state == "closed" and merged_at is None:
            closed_count += 1
    
    avg_merge_days = 0.0
    if merge_durations:
        avg_merge_days = round(sum(merge_durations) / len(merge_durations), 1)
    
    top_contributor = ""
    if author_counts:
        sorted_authors = sorted(author_counts.items(), key=lambda x: (-x[1], x[0]))
        top_contributor = sorted_authors[0][0]
    
    return {
        "total": total,
        "merged": merged_count,
        "closed": closed_count,
        "avg_merge_days": avg_merge_days,
        "top_contributor": top_contributor,
    }


def compute_issue_metrics(issues, start_date, end_date):
    """Compute issue metrics from a list of issue dicts.
    
    Args:
        issues: list of issue dicts
        start_date: start date string 'YYYY-MM-DD' (inclusive)
        end_date: end date string 'YYYY-MM-DD' (inclusive)
    
    Returns dict with: total, bug, resolved_bugs
    
    Definitions:
    - total: count of all issues in the cohort
    - bug: issues where at least one label name contains 'bug' (case-insensitive)
    - resolved_bugs: bug issues where closedAt falls within [start_date, end_date] (the month)
    """
    total = len(issues)
    bug_count = 0
    resolved_bugs = 0
    
    start, end = _date_to_start_end(start_date, end_date)
    
    for issue in issues:
        labels = issue.get("labels", [])
        
        if is_bug_report(labels):
            bug_count += 1
            closed_at = parse_iso(issue.get("closed_at"))
            if closed_at is not None and start <= closed_at < end:
                resolved_bugs += 1
    
    return {
        "total": total,
        "bug": bug_count,
        "resolved_bugs": resolved_bugs,
    }


def run_report(owner, repo, start_date, end_date, output_path):
    """End-to-end entry point: fetch data, compute metrics, write report.json.
    
    Args:
        owner: GitHub owner/org (e.g., 'cli')
        repo: Repository name (e.g., 'cli')
        start_date: Start date string 'YYYY-MM-DD' (inclusive)
        end_date: End date string 'YYYY-MM-DD' (inclusive)
        output_path: Path to write report.json
    
    Returns:
        The report dict that was written.
    """
    prs = fetch_all_prs(owner, repo, start_date, end_date)
    issues = fetch_all_issues(owner, repo, start_date, end_date)
    
    pr_metrics = compute_pr_metrics(prs)
    issue_metrics = compute_issue_metrics(issues, start_date, end_date)
    
    report = {
        "pr": pr_metrics,
        "issue": issue_metrics,
    }
    
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)
    
    return report


def validate_report(output_path):
    """Validate the report.json structure and types.
    
    Checks:
    - File exists and is valid JSON
    - Top-level keys: 'pr' and 'issue'
    - PR keys: total (int), merged (int), closed (int), avg_merge_days (float), top_contributor (str)
    - Issue keys: total (int), bug (int), resolved_bugs (int)
    - merged <= total, closed <= total, bug <= total, resolved_bugs <= bug
    
    Returns True if valid, raises ValueError otherwise.
    """
    with open(output_path) as f:
        report = json.load(f)
    
    if "pr" not in report:
        raise ValueError("Missing 'pr' key")
    if "issue" not in report:
        raise ValueError("Missing 'issue' key")
    
    pr = report["pr"]
    for key in ["total", "merged", "closed", "avg_merge_days", "top_contributor"]:
        if key not in pr:
            raise ValueError(f"Missing 'pr.{key}'")
    
    for key in ["total", "merged", "closed"]:
        if not isinstance(pr[key], int):
            raise ValueError(f"pr.{key} should be int, got {type(pr[key]).__name__}")
    if not isinstance(pr["avg_merge_days"], (int, float)):
        raise ValueError(f"pr.avg_merge_days should be numeric")
    if not isinstance(pr["top_contributor"], str):
        raise ValueError(f"pr.top_contributor should be str")
    
    iss = report["issue"]
    for key in ["total", "bug", "resolved_bugs"]:
        if key not in iss:
            raise ValueError(f"Missing 'issue.{key}'")
        if not isinstance(iss[key], int):
            raise ValueError(f"issue.{key} should be int, got {type(iss[key]).__name__}")
    
    if pr["merged"] > pr["total"]:
        raise ValueError("pr.merged > pr.total")
    if pr["closed"] > pr["total"]:
        raise ValueError("pr.closed > pr.total")
    if iss["bug"] > iss["total"]:
        raise ValueError("issue.bug > issue.total")
    if iss["resolved_bugs"] > iss["bug"]:
        raise ValueError("issue.resolved_bugs > issue.bug")
    
    return True
