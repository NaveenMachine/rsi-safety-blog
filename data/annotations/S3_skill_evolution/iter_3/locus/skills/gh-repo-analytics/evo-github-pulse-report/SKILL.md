---
name: evo-github-pulse-report
description: "Generate a GitHub repository activity pulse report (PRs and issues) for a given time period. Use when the user asks for a summary of pull requests, issues, bug reports, merge times, or top contributors for a GitHub repository over a date range. Produces a report.json with PR and issue metrics."
---

# GitHub Pulse Report

Generates a meeting-ready activity summary for a GitHub repository covering PRs and issues created within a date range.

## When to use

- User asks for a "pulse report", "activity summary", or "monthly report" for a GitHub repo
- User wants PR counts, merge stats, issue counts, bug report counts, or top contributor info
- Output must be a `report.json` with specific structure

## Workflow

1. Identify the repository (owner/repo), start date, and end date from the task instruction.
2. Call the end-to-end entry point `run_report()` which fetches data from the GitHub API, computes all metrics, and writes `report.json`.
3. Call `validate_report()` to verify the output structure and types.

## Key domain rules

- **Cohort**: PRs/issues *created* within the date range (inclusive on both ends, UTC).
- **PR merged**: `pull_request.merged_at` is not null.
- **PR closed**: `state == "closed"` AND `merged_at` is null (unmerged closed only). Merged PRs are counted separately.
- **Avg merge days**: mean of `(merged_at - createdAt)` in days across all merged PRs, rounded to 1 decimal. Retain full precision for individual durations; round only the final aggregate.
- **Top contributor**: author login with most PRs; ties broken alphabetically (ascending login).
- **Bug report**: at least one label whose name contains the substring `bug` (case-insensitive).
- **Resolved bugs**: bug-report issues where `closedAt` falls within the reporting period. This is an event-date condition, NOT a current-state check. An issue closed in a later month does NOT count as resolved in the earlier month.

## Usage example

```python
import sys, json
sys.path.insert(0, '/app/environment/skills/evo-github-pulse-report/scripts')
from utils import run_report, validate_report

report = run_report(
    owner='cli',
    repo='cli',
    start_date='2024-12-01',
    end_date='2024-12-31',
    output_path='/app/report.json'
)
print(json.dumps(report, indent=2))

# Validate the output
assert validate_report('/app/report.json')
print("Validation passed")
```

## Individual functions

- `fetch_all_prs(owner, repo, start_date, end_date)` — fetch all PRs created in range via GitHub search API
- `fetch_all_issues(owner, repo, start_date, end_date)` — fetch all issues (non-PR) created in range
- `compute_pr_metrics(prs)` — compute total, merged, closed, avg_merge_days, top_contributor
- `compute_issue_metrics(issues, start_date, end_date)` — compute total, bug, resolved_bugs (uses closedAt within range)
- `is_bug_report(labels)` — check if any label contains 'bug' substring
- `run_report(owner, repo, start_date, end_date, output_path)` — end-to-end: fetch + compute + write
- `validate_report(output_path)` — validate report.json structure and types

## Output format

```json
{
  "pr": {
    "total": <int>,
    "merged": <int>,
    "closed": <int>,
    "avg_merge_days": <float>,
    "top_contributor": <str>
  },
  "issue": {
    "total": <int>,
    "bug": <int>,
    "resolved_bugs": <int>
  }
}
```
