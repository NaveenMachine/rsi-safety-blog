---
name: evo-github-monthly-pulse
description: "Produce a meeting-ready monthly GitHub community-pulse report (report.json) for a repository. Use when asked to summarize a repo's PR and issue activity for a calendar month: PR total/merged/closed/avg time-to-merge/top contributor, and issue total/bug-report count/resolved bugs. Fetches live from the GitHub REST search API, follows pagination, and distinguishes creation cohort vs closure-event vs current state." 
---

# GitHub Monthly Community Pulse

Compiles a `report.json` with PR and issue activity for a calendar month, using
the exact structure required by the task. All data is fetched live from the
GitHub REST search API at runtime; no instance values are hard-coded.

## When to use
Trigger for any request to summarize a GitHub repo's PR/issue activity for a
calendar month into a structured JSON report.

## Key semantic distinctions (from public GitHub data semantics)
- **Creation cohort**: records whose `created_at` falls in the half-open UTC
  interval `[start, end)` (e.g. `2024-12-01` to `2024-12-31` means created on or
  after Dec 1 00:00 UTC and before Jan 1 00:00 UTC).
- **Merged**: current merged state, i.e. `pull_request.merged_at` is not null.
- **Closed (unmerged)**: `closed_at` is not null AND `merged_at` is null. The
  task defines `merged` and `closed` as separate fields, so `closed` excludes
  merged PRs.
- **avg_merge_days**: mean of `merged_at - created_at` in days across merged PRs,
  full precision per record, round only the final aggregate to 1 decimal.
- **top_contributor**: author login with the most PRs; deterministic tie-break is
  highest count then lexicographically smallest login.
- **bug report**: an issue with at least one label whose name (case-insensitive)
  contains the substring `bug`. Count the issue once even if several labels match.
- **resolved_bugs**: bug issues whose `closed_at` falls within `[start, end)` —
  a closure *event* during the month, NOT the current `state == closed`.

## Retrieval completeness
The search API returns all states and includes `merged_at`, `closed_at`,
`state`, `user`, and `labels`. Follow pagination until no next page remains and
deduplicate by repository-local number. Use `per_page=100`.

## Runnable end-to-end example (fresh agent)
Adapt the three arguments (repo, start, end, output path) to the current task.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-github-monthly-pulse/scripts')
from utils import build_report, write_report, validate_report

repo = "cli/cli"
start, end = "2024-12-01", "2024-12-31"
out = "/app/report.json"

report = build_report(repo, start, end)
write_report(report, out)
ok, errors = validate_report(report, out)
print("report:", report)
print("valid:", ok, errors)
assert ok, errors
```

## Helper functions (scripts/utils.py)
- `fetch_items(repo, kind, start, end, per_page=100)` — paginated search for
  `kind` in `'pr'|'issue'` created in `[start, end)`; dedupes by number.
- `pr_metrics(items, start, end)` — returns the `pr` dict (total, merged,
  closed, avg_merge_days, top_contributor).
- `issue_metrics(items, start, end)` — returns the `issue` dict (total, bug,
  resolved_bugs).
- `build_report(repo, start, end)` — orchestrates fetch + metrics.
- `write_report(report, path)` — writes JSON with the exact required structure.
- `validate_report(report, path=None)` — checks keys, types, and invariants
  (total >= merged+closed, bug <= total, resolved_bugs <= bug); re-reads disk
  when `path` is given.

## Notes
- Set `GH_TOKEN`/`GITHUB_TOKEN` if rate limits are an issue; otherwise the
  unauthenticated limit (60 req/hr) is enough for a single month (2 requests).
- Timestamps are ISO-8601 UTC; parsing normalizes `Z` to `+00:00`.
