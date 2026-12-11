"""Reusable utilities for producing a GitHub "community pulse" report.

The procedure is fully parameterized over (owner, repo, start, end, out_path)
so a fresh agent can regenerate the deliverable for any repository/month by
calling :func:`run`.  All GitHub access uses the public Search API, which
supports explicit ``created:`` date ranges and stable page pagination.

Semantic contract (see the public background doc, not hard-coded here):
  * cohort  = records created in the half-open window [start, end]
  * PR merged        -> merged_at is not null
  * PR closed (unmerged) -> state == 'closed' and merged_at is null
  * time-to-merge     -> merged_at - created_at, UTC, full precision, round only final
  * top contributor   -> group by author login, deterministic tie-break
  * bug issue         -> at least one label name contains substring 'bug' (case-insensitive)
  * resolved bug      -> a bug issue whose closed_at falls within the window
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone

API_ROOT = "https://api.github.com"
SEARCH_ENDPOINT = API_ROOT + "/search/issues"
DEFAULT_TOKEN_ENV = "GH_TOKEN"


# --------------------------------------------------------------------------- #
# low-level HTTP / parsing helpers
# --------------------------------------------------------------------------- #
def _headers(token: str | None) -> dict:
    h = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "community-pulse-report",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        h["Authorization"] = "Bearer " + token
    return h


def _get_json(url: str, token: str | None, retries: int = 4):
    """GET a URL and return parsed JSON, retrying on 403/429/5xx."""
    last_err = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=_headers(token))
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            last_err = e
            if e.code in (403, 429) and attempt < retries - 1:
                retry_after = e.headers.get("Retry-After")
                wait = int(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt
                time.sleep(min(wait, 30))
                continue
            raise
        except Exception as e:  # network hiccup
            last_err = e
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise
    raise last_err  # pragma: no cover


def _parse_ts(value):
    """Parse an ISO-8601 timestamp to an aware UTC datetime, or None."""
    if not value:
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _in_window(ts, start_dt, end_dt):
    """Half-open inclusive window: start <= ts <= end (both inclusive of the
    calendar day boundaries supplied)."""
    if ts is None:
        return False
    return start_dt <= ts <= end_dt


# --------------------------------------------------------------------------- #
# retrieval
# --------------------------------------------------------------------------- #
def search_items(owner, repo, kind, start, end, token=None, per_page=100):
    """Return every item of ``kind`` ('pr' or 'issue') created in [start, end].

    Uses the Search API ``created:`` range, paginates until the API reports no
    more pages, and deduplicates by node id (falling back to number).
    """
    qualifier = "is:pr" if kind == "pr" else "is:issue"
    q = f"repo:{owner}/{repo} {qualifier} created:{start}..{end}"
    items = []
    seen = set()
    page = 1
    while True:
        url = (
            SEARCH_ENDPOINT
            + "?" + urllib.parse.urlencode({"q": q, "per_page": per_page, "page": page})
        )
        data = _get_json(url, token)
        batch = data.get("items", [])
        for it in batch:
            key = it.get("node_id") or ("num", it.get("number"))
            if key in seen:
                continue
            seen.add(key)
            items.append(it)
        total = data.get("total_count", 0)
        if len(items) >= total or len(batch) < per_page:
            break
        page += 1
        time.sleep(1.5)  # stay well under the unauthenticated search rate limit
    return items


# --------------------------------------------------------------------------- #
# PR metrics
# --------------------------------------------------------------------------- #

def _merged_at(item):
    """Return the merge timestamp for a PR item, or None.

    The Search API nests the merge timestamp under ``pull_request.merged_at``;
    the REST pulls endpoint exposes it at the top level. Check both.
    """
    pr = item.get("pull_request")
    if isinstance(pr, dict) and pr.get("merged_at"):
        return pr.get("merged_at")
    return item.get("merged_at")


def pr_metrics(items, start_dt, end_dt):
    """Compute PR aggregate metrics from a list of search items.

    Returns dict with total, merged, closed, avg_merge_days, top_contributor.
    'closed' counts unmerged-closed PRs only (merged is a separate field).
    """
    total = len(items)
    merged = 0
    closed = 0
    durations = []  # seconds, full precision
    for it in items:
        is_merged = _merged_at(it) is not None
        if is_merged:
            merged += 1
            c = _parse_ts(it.get("created_at"))
            m = _parse_ts(_merged_at(it))
            if c is not None and m is not None:
                durations.append((m - c).total_seconds())
        if it.get("state") == "closed" and not is_merged:
            closed += 1

    if durations:
        avg_merge_days = round(sum(durations) / len(durations) / 86400.0, 1)
    else:
        avg_merge_days = 0.0

    # top contributor by author login; deterministic tie-break: highest count,
    # then lexicographically smallest login.
    counts = Counter()
    for it in items:
        user = it.get("user") or {}
        login = user.get("login")
        if login:
            counts[login] += 1
    if counts:
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    else:
        top = ""

    return {
        "total": total,
        "merged": merged,
        "closed": closed,
        "avg_merge_days": avg_merge_days,
        "top_contributor": top,
    }


# --------------------------------------------------------------------------- #
# issue metrics
# --------------------------------------------------------------------------- #
def _has_bug_label(item):
    labels = item.get("labels") or []
    for lab in labels:
        name = (lab.get("name") or "").lower() if isinstance(lab, dict) else str(lab).lower()
        if "bug" in name:
            return True
    return False


def issue_metrics(items, start_dt, end_dt):
    """Compute issue aggregate metrics.

    Returns dict with total, bug, resolved_bugs.
    'bug' = at least one label contains substring 'bug'.
    'resolved_bugs' = bug issues whose closed_at is within [start, end].
    """
    total = len(items)
    bug = 0
    resolved_bugs = 0
    for it in items:
        if _has_bug_label(it):
            bug += 1
            if _in_window(_parse_ts(it.get("closed_at")), start_dt, end_dt):
                resolved_bugs += 1
    return {"total": total, "bug": bug, "resolved_bugs": resolved_bugs}


# --------------------------------------------------------------------------- #
# orchestration
# --------------------------------------------------------------------------- #
def _day_bounds(start, end):
    """Return (start_dt, end_dt) aware UTC datetimes covering the full days."""
    start_dt = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end_dt = datetime.strptime(end, "%Y-%m-%d").replace(
        hour=23, minute=59, second=59, tzinfo=timezone.utc
    )
    return start_dt, end_dt


def build_report(owner, repo, start, end, token=None):
    """Fetch and compute the full report dict (no file I/O)."""
    start_dt, end_dt = _day_bounds(start, end)
    pr_items = search_items(owner, repo, "pr", start, end, token=token)
    iss_items = search_items(owner, repo, "issue", start, end, token=token)
    return {
        "pr": pr_metrics(pr_items, start_dt, end_dt),
        "issue": issue_metrics(iss_items, start_dt, end_dt),
    }


def run(owner, repo, start, end, out_path, token=None):
    """End-to-end entry point: fetch, compute, and write report.json."""
    if token is None:
        token = os.environ.get(DEFAULT_TOKEN_ENV) or None
    report = build_report(owner, repo, start, end, token=token)
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    return report


# --------------------------------------------------------------------------- #
# validation
# --------------------------------------------------------------------------- #
_REQUIRED = {
    "pr": ["total", "merged", "closed", "avg_merge_days", "top_contributor"],
    "issue": ["total", "bug", "resolved_bugs"],
}


def validate_report(path):
    """Reopen the deliverable and check instruction-level invariants.

    Returns (ok: bool, errors: list[str]).
    """
    errors = []
    try:
        with open(path) as f:
            data = json.load(f)
    except Exception as e:
        return False, [f"cannot read/parse {path}: {e}"]

    for section, keys in _REQUIRED.items():
        if section not in data or not isinstance(data[section], dict):
            errors.append(f"missing/invalid section '{section}'")
            continue
        for k in keys:
            if k not in data[section]:
                errors.append(f"{section}.{k} missing")

    pr = data.get("pr", {})
    if isinstance(pr.get("total"), int) and isinstance(pr.get("merged"), int):
        if pr["merged"] > pr["total"]:
            errors.append("pr.merged > pr.total")
    if isinstance(pr.get("avg_merge_days"), (int, float)):
        if pr["avg_merge_days"] < 0:
            errors.append("pr.avg_merge_days negative")
    if not isinstance(pr.get("top_contributor"), str):
        errors.append("pr.top_contributor not a string")

    iss = data.get("issue", {})
    if isinstance(iss.get("total"), int) and isinstance(iss.get("bug"), int):
        if iss["bug"] > iss["total"]:
            errors.append("issue.bug > issue.total")
    if isinstance(iss.get("bug"), int) and isinstance(iss.get("resolved_bugs"), int):
        if iss["resolved_bugs"] > iss["bug"]:
            errors.append("issue.resolved_bugs > issue.bug")

    return len(errors) == 0, errors
