"""
Reusable helpers for producing a monthly GitHub community-pulse report.

All data is fetched live from the GitHub REST search API at runtime. No
instance-specific values are hard-coded; the repo, month, and output path are
supplied by the caller (or read from environment as documented defaults).
"""
import json
import os
import urllib.request
import urllib.parse
from datetime import datetime, timezone

API_BASE = "https://api.github.com"


def _request(url, headers=None):
    """Perform a GET request, return (parsed_json, response_headers)."""
    h = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "community-pulse-skill",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        h["Authorization"] = "Bearer " + token
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body), dict(resp.headers)


def fetch_items(repo, kind, start, end, per_page=100):
    """
    Fetch all PRs (kind='pr') or issues (kind='issue') created in the half-open
    UTC interval [start, end). Follows pagination until no next page remains and
    deduplicates by repository-local number.

    start, end: ISO date strings 'YYYY-MM-DD' (interpreted as UTC midnight).
    Returns a list of raw item dicts.
    """
    q = f"repo:{repo} is:{kind} created:{start}..{end}"
    items = []
    seen = set()
    page = 1
    while True:
        url = (API_BASE + "/search/issues?" + urllib.parse.urlencode({
            "q": q, "per_page": per_page, "page": page,
        }))
        data, _ = _request(url)
        batch = data.get("items", [])
        for it in batch:
            num = it.get("number")
            if num in seen:
                continue
            seen.add(num)
            items.append(it)
        total = data.get("total_count", 0)
        if page * per_page >= total or not batch:
            break
        page += 1
    return items


def _parse_ts(s):
    """Parse an ISO-8601 timestamp to an aware UTC datetime, or None."""
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    return datetime.fromisoformat(s).astimezone(timezone.utc)


def _month_bounds(start, end):
    """Return (start_dt, end_dt) aware UTC datetimes for half-open interval."""
    return (
        datetime.fromisoformat(start + "T00:00:00+00:00"),
        datetime.fromisoformat(end + "T00:00:00+00:00"),
    )


def pr_metrics(items, start, end):
    """
    Compute PR metrics for the creation cohort.
    - total: all PRs created in window
    - merged: current merged state (mergedAt is not null)
    - closed: current closed-but-unmerged state (closedAt not null and mergedAt null)
    - avg_merge_days: mean(mergedAt - createdAt) in days over merged PRs, rounded 1dp
    - top_contributor: author login with most PRs (deterministic: max count, then lexicographic)
    """
    total = len(items)
    merged = 0
    closed = 0
    durations = []
    authors = {}
    for it in items:
        created = _parse_ts(it.get("created_at"))
        merged_at = _parse_ts((it.get("pull_request") or {}).get("merged_at"))
        closed_at = _parse_ts(it.get("closed_at"))
        if merged_at is not None:
            merged += 1
            if created is not None:
                durations.append((merged_at - created).total_seconds() / 86400.0)
        elif closed_at is not None:
            closed += 1
        user = (it.get("user") or {}).get("login")
        if user:
            authors[user] = authors.get(user, 0) + 1
    avg = round(sum(durations) / len(durations), 1) if durations else 0.0
    top = ""
    if authors:
        # deterministic: highest count, tie broken by lexicographically smallest login
        top = sorted(authors.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return {
        "total": total,
        "merged": merged,
        "closed": closed,
        "avg_merge_days": avg,
        "top_contributor": top,
    }


def _is_bug(it):
    """True if any label name (case-insensitive) contains the substring 'bug'."""
    for lab in it.get("labels") or []:
        name = (lab.get("name") or "").lower()
        if "bug" in name:
            return True
    return False


def issue_metrics(items, start, end):
    """
    Compute issue metrics for the creation cohort.
    - total: all issues created in window
    - bug: issues with at least one label containing 'bug'
    - resolved_bugs: bug issues whose closedAt falls within [start, end) (closure event)
    """
    start_dt, end_dt = _month_bounds(start, end)
    total = len(items)
    bug = 0
    resolved_bugs = 0
    for it in items:
        if not _is_bug(it):
            continue
        bug += 1
        closed_at = _parse_ts(it.get("closed_at"))
        if closed_at is not None and start_dt <= closed_at < end_dt:
            resolved_bugs += 1
    return {
        "total": total,
        "bug": bug,
        "resolved_bugs": resolved_bugs,
    }


def build_report(repo, start, end):
    """End-to-end: fetch PRs and issues, compute metrics, return report dict."""
    pr_items = fetch_items(repo, "pr", start, end)
    issue_items = fetch_items(repo, "issue", start, end)
    report = {
        "pr": pr_metrics(pr_items, start, end),
        "issue": issue_metrics(issue_items, start, end),
    }
    return report


def write_report(report, path):
    """Write the report JSON to path with the exact required structure."""
    with open(path, "w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    return path


def validate_report(report, path=None):
    """
    Validate structure, types, and internal invariants. Returns (ok, errors).
    If path is given, also re-reads the file from disk and validates it.
    """
    errors = []
    if path is not None:
        with open(path) as f:
            disk = json.load(f)
        if disk != report:
            errors.append("on-disk report differs from in-memory report")
        report = disk
    if set(report.keys()) != {"pr", "issue"}:
        errors.append("top-level keys must be exactly {pr, issue}")
    pr = report.get("pr", {})
    for k, t in [("total", int), ("merged", int), ("closed", int), ("avg_merge_days", float), ("top_contributor", str)]:
        if k not in pr:
            errors.append(f"pr.{k} missing")
        elif not isinstance(pr[k], t) or isinstance(pr[k], bool):
            errors.append(f"pr.{k} must be {t.__name__}")
    if pr.get("total", 0) < pr.get("merged", 0) + pr.get("closed", 0):
        errors.append("pr.total must be >= merged + closed")
    iss = report.get("issue", {})
    for k, t in [("total", int), ("bug", int), ("resolved_bugs", int)]:
        if k not in iss:
            errors.append(f"issue.{k} missing")
        elif not isinstance(iss[k], t) or isinstance(iss[k], bool):
            errors.append(f"issue.{k} must be {t.__name__}")
    if iss.get("bug", 0) > iss.get("total", 0):
        errors.append("issue.bug cannot exceed issue.total")
    if iss.get("resolved_bugs", 0) > iss.get("bug", 0):
        errors.append("issue.resolved_bugs cannot exceed issue.bug")
    return (len(errors) == 0, errors)
