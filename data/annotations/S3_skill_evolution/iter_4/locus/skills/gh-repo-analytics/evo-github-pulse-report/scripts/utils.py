"""GitHub monthly pulse report utilities.

Small, independently testable functions plus a thin end-to-end entry point.
Uses the GitHub REST search API (no auth required for public repos, 60 req/hr).
"""
import json
import sys
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone

GITHUB_API = "https://api.github.com"


def _http_get(url, headers=None, max_retries=3):
    """GET a URL with retries and rate-limit awareness. Returns parsed JSON."""
    hdrs = {"Accept": "application/vnd.github+json", "User-Agent": "pulse-report"}
    if headers:
        hdrs.update(headers)
    for attempt in range(max_retries):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 403:
                # rate limited - wait until reset
                reset = e.headers.get("X-RateLimit-Reset")
                if reset:
                    wait = max(int(reset) - int(time.time()), 0) + 2
                    print(f"Rate limited, waiting {wait}s...", file=sys.stderr)
                    time.sleep(wait)
                    continue
            raise
        except Exception:
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise
    raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts")


def search_items(repo, query, per_page=100):
    """Search GitHub issues/PRs with pagination. Returns list of all items."""
    items = []
    page = 1
    while True:
        params = urllib.parse.urlencode({"q": query, "per_page": per_page, "page": page})
        url = f"{GITHUB_API}/search/issues?{params}"
        data = _http_get(url)
        items.extend(data.get("items", []))
        total = data.get("total_count", 0)
        if len(items) >= total or not data.get("items"):
            break
        page += 1
        time.sleep(2)  # be polite to search API (10 req/min unauth)
    return items


def parse_dt(s):
    """Parse ISO 8601 timestamp to UTC datetime. Returns None if s is None."""
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def in_window(dt, start, end):
    """Check if datetime is in half-open interval [start, end)."""
    if dt is None:
        return False
    return start <= dt < end


def filter_created_in_month(items, start, end):
    """Filter items to those created in [start, end)."""
    return [it for it in items if in_window(parse_dt(it.get("created_at")), start, end)]


def compute_pr_stats(prs, start, end):
    """Compute PR statistics from a list of PR items.
    
    Returns dict with total, merged, closed, avg_merge_days, top_contributor.
    - total: PRs created in window
    - merged: PRs with merged_at not None (current state)
    - closed: PRs with state == 'closed' AND merged_at is None (unmerged closed)
    - avg_merge_days: mean(mergedAt - createdAt) in days, 1 decimal
    - top_contributor: login with most PRs (deterministic tie: first alphabetically)
    """
    total = len(prs)
    merged = [p for p in prs if p.get("pull_request", {}).get("merged_at") is not None]
    closed = [p for p in prs if p.get("state") == "closed" and p.get("pull_request", {}).get("merged_at") is None]
    
    durations = []
    for p in merged:
        created = parse_dt(p.get("created_at"))
        merged_at = parse_dt(p.get("pull_request", {}).get("merged_at"))
        if created and merged_at:
            durations.append((merged_at - created).total_seconds() / 86400.0)
    
    avg_days = round(sum(durations) / len(durations), 1) if durations else 0.0
    
    # Top contributor: group by author login, handle nulls
    from collections import Counter
    authors = Counter()
    for p in prs:
        user = p.get("user", {})
        login = user.get("login") if user else None
        if login:
            authors[login] += 1
    
    if authors:
        max_count = max(authors.values())
        top = sorted([a for a, c in authors.items() if c == max_count])[0]
    else:
        top = "unknown"
    
    return {
        "total": total,
        "merged": len(merged),
        "closed": len(closed),
        "avg_merge_days": avg_days,
        "top_contributor": top,
    }


def compute_issue_stats(issues, start, end):
    """Compute issue statistics from a list of issue items.
    
    Returns dict with total, bug, resolved_bugs.
    - total: issues created in window
    - bug: issues with at least one label containing 'bug' (case-insensitive)
    - resolved_bugs: bug issues with closed_at in [start, end)
    """
    total = len(issues)
    
    def is_bug(issue):
        labels = issue.get("labels", [])
        return any("bug" in lbl.get("name", "").lower() for lbl in labels)
    
    bugs = [i for i in issues if is_bug(i)]
    resolved_bugs = [i for i in bugs if in_window(parse_dt(i.get("closed_at")), start, end)]
    
    return {
        "total": total,
        "bug": len(bugs),
        "resolved_bugs": len(resolved_bugs),
    }


def build_report(repo, start_date, end_date, output_path):
    """End-to-end: fetch PRs and issues, compute stats, write report.json.
    
    Args:
        repo: GitHub repo in 'owner/name' format
        start_date: 'YYYY-MM-DD' inclusive start
        end_date: 'YYYY-MM-DD' exclusive end
        output_path: path to write report.json
    
    Returns the report dict.
    """
    start = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc)
    
    print(f"Fetching PRs for {repo} created {start_date}..{end_date}...", file=sys.stderr)
    pr_query = f"repo:{repo} is:pr created:{start_date}..{end_date}"
    prs = search_items(repo, pr_query)
    prs = filter_created_in_month(prs, start, end)
    print(f"  Found {len(prs)} PRs", file=sys.stderr)
    
    time.sleep(2)
    
    print(f"Fetching issues for {repo} created {start_date}..{end_date}...", file=sys.stderr)
    issue_query = f"repo:{repo} is:issue created:{start_date}..{end_date}"
    issues = search_items(repo, issue_query)
    issues = filter_created_in_month(issues, start, end)
    print(f"  Found {len(issues)} issues", file=sys.stderr)
    
    pr_stats = compute_pr_stats(prs, start, end)
    issue_stats = compute_issue_stats(issues, start, end)
    
    report = {"pr": pr_stats, "issue": issue_stats}
    
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"Report written to {output_path}", file=sys.stderr)
    
    return report


def validate_report(report_path):
    """Validate the report JSON structure and types."""
    with open(report_path) as f:
        report = json.load(f)
    
    errors = []
    for key in ("pr", "issue"):
        if key not in report:
            errors.append(f"Missing top-level key: {key}")
    
    pr = report.get("pr", {})
    for key, typ in [("total", int), ("merged", int), ("closed", int),
                     ("avg_merge_days", (int, float)), ("top_contributor", str)]:
        if key not in pr:
            errors.append(f"Missing pr.{key}")
        elif not isinstance(pr[key], typ):
            errors.append(f"pr.{key} wrong type: {type(pr[key]).__name__} != {typ}")
    
    issue = report.get("issue", {})
    for key, typ in [("total", int), ("bug", int), ("resolved_bugs", int)]:
        if key not in issue:
            errors.append(f"Missing issue.{key}")
        elif not isinstance(issue[key], typ):
            errors.append(f"issue.{key} wrong type: {type(issue[key]).__name__} != {typ}")
    
    if errors:
        raise ValueError(f"Validation failed: {errors}")
    print(f"Validation passed: {report_path}", file=sys.stderr)
    return report
