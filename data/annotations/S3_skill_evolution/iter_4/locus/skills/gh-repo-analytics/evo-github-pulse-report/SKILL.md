---
name: evo-github-pulse-report
description: "Generate a monthly GitHub repository activity report (PRs, issues, bugs) using the GitHub REST search API. Use when the task requires counting PRs/issues created in a date range, computing merge times, identifying top contributors, and classifying bug reports by label substring."
---

# GitHub Monthly Pulse Report

Generates a `report.json` summarizing a repository's PR and issue activity for a given month.

## Usage

```python
import sys, json
sys.path.insert(0, '/app/environment/skills/evo-github-pulse-report/scripts')
from utils import build_report, validate_report

# NOTE: end_date is EXCLUSIVE. For "Dec 1 to Dec 31", use end_date='2025-01-01'.
report = build_report(
    repo="cli/cli",
    start_date="2024-12-01",
    end_date="2025-01-01",
    output_path="/app/report.json"
)
print(json.dumps(report, indent=2))

validate_report("/app/report.json")
```

## Key semantics

- **Creation cohort**: items with `createdAt` in `[start_date, end_date)` (half-open UTC).
  - When the instruction says "from X to Y" inclusive of both dates, pass `end_date` as the day AFTER Y.
- **Merged PRs**: `pull_request.merged_at` is not null (current state as of query time).
- **Closed PRs**: `state == "closed"` AND `merged_at is None` (unmerged closed only; merged PRs are NOT counted as closed).
- **Avg merge days**: mean of `(mergedAt - createdAt)` in days over merged PRs, rounded to 1 decimal.
- **Top contributor**: author login with most PRs; ties broken alphabetically (first in sorted order).
- **Bug issue**: at least one label whose name contains the substring `bug` (case-insensitive).
- **Resolved bugs**: bug issues with `closedAt` in `[start_date, end_date)` (closed during the month).

## Functions

- `search_items(repo, query, per_page=100)` — paginated GitHub search
- `parse_dt(s)` — ISO 8601 → UTC datetime
- `in_window(dt, start, end)` — half-open interval check
- `filter_created_in_month(items, start, end)` — filter by creation time
- `compute_pr_stats(prs, start, end)` — PR statistics
- `compute_issue_stats(issues, start, end)` — issue statistics
- `build_report(repo, start_date, end_date, output_path)` — end-to-end entry point
- `validate_report(report_path)` — structural validation

## Rate limiting

Unauthenticated GitHub API allows 60 requests/hour. The search API allows 10 requests/min.
The script uses 2 requests (PR search + issue search) with a 2-second delay between them.
