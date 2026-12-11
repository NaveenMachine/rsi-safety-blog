---
name: evo-github-pulse-report
description: "Generate a GitHub repository activity pulse report (PR and issue metrics) for a given time window. Use when asked to summarize PR/issue activity, compute merge times, identify top contributors, or produce a report.json from GitHub API data."
---

# GitHub Pulse Report

Generates a `report.json` summarizing pull request and issue activity for a GitHub repository over a specified time window.

## When to use
- Task asks to count PRs/issues created in a period
- Task asks for merge statistics, top contributors, or bug report counts
- Task asks to produce a `report.json` with PR and issue metrics

## Workflow

1. Identify the repository (owner/name), time window (start/end dates), and output path from the task instruction.
2. Run the end-to-end entry point to fetch data and generate the report.
3. Validate the output.

## End-to-end usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-github-pulse-report/scripts')
from utils import generate_report, validate_report

# Generate the report
report = generate_report(
    repo_owner='cli',
    repo_name='cli',
    start_str='2024-12-01',
    end_str='2024-12-31',
    output_path='/app/report.json'
)
print(json.dumps(report, indent=2))

# Validate
validate_report('/app/report.json')
```

## Key semantics (from GitHub API docs)

- **Creation cohort**: filter by `created_at` in `[start, end)` (half-open interval, UTC)
- **Merged PRs**: `state == 'closed'` AND `merged_at` is not null
- **Closed (unmerged) PRs**: `state == 'closed'` AND `merged_at` is null
- **Time-to-merge**: `merged_at - created_at` in days, averaged over all merged PRs, rounded to 1 decimal
- **Top contributor**: author with most PRs in the cohort; ties broken alphabetically
- **Bug report**: at least one label whose name contains substring `bug` (case-insensitive)
- **Resolved bugs**: bug issues whose `closed_at` falls in `[start, end)`
- **Pagination**: follow all pages until empty response; use `per_page=100`
- **Issues endpoint**: `/issues` includes PRs — filter out records with a `pull_request` key

## Utility functions

All in `scripts/utils.py`:

- `fetch_all(url_template, params, token=None)` — paginated API fetcher
- `parse_ts(ts_str)` — parse ISO 8601 timestamp to UTC datetime
- `in_window(dt, start, end)` — half-open interval check
- `compute_pr_metrics(prs, start, end)` — compute all PR metrics
- `compute_issue_metrics(issues, start, end)` — compute all issue metrics
- `generate_report(owner, name, start, end, output_path, token=None)` — end-to-end entry point
- `validate_report(report_path)` — validate output structure and types
