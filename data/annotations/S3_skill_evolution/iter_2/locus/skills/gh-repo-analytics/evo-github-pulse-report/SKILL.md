---
name: evo-github-pulse-report
description: "Produce a meeting-ready 'community pulse' report.json for a GitHub repository over a date range: PR totals (created/merged/closed, avg time-to-merge, top contributor) and issue totals (created, bug-report count by label substring, resolved bugs). Use when asked to summarize a repo's monthly activity into the fixed pr/issue JSON schema. Works unauthenticated via the public GitHub Search API." 
---

# GitHub Community Pulse Report

Turn raw GitHub activity for a repository + date range into a clean `report.json`
matching this exact schema:

```json
{
  "pr": {"total": 0, "merged": 0, "closed": 0, "avg_merge_days": 0.0, "top_contributor": ""},
  "issue": {"total": 0, "bug": 0, "resolved_bugs": 0}
}
```

## Semantic rules (derived from public GitHub data semantics)

- **Cohort** = records *created* in the window `[start, end]` (both calendar days
  fully included). Use the `created_at` field, not current state.
- **pr.total** = number of PRs created in the window.
- **pr.merged** = PRs whose `merged_at` is non-null (as of today).
- **pr.closed** = PRs that are `state == "closed"` **and not merged** (unmerged
  closed). Merged and closed are separate fields per the contract.
- **pr.avg_merge_days** = mean of `merged_at - created_at` over merged PRs,
  computed in UTC at full precision, rounded to 1 decimal only at the end.
- **pr.top_contributor** = author login with the most PRs; deterministic tie-break
  = highest count, then lexicographically smallest login.
- **issue.total** = issues (not PRs) created in the window.
- **issue.bug** = issues with at least one label whose name contains the substring
  `bug` (case-insensitive; matches `bug`, `type: bug`, `kind/bug`, ...).
- **issue.resolved_bugs** = bug issues whose `closed_at` falls within the window
  (closed during the month, not merely currently closed).

## Retrieval approach

Use the **GitHub Search API** (`/search/issues`), which supports explicit
`created:YYYY-MM-DD..YYYY-MM-DD` ranges and stable page pagination — unlike the
list endpoints, which ignore the range filter and fail with 422 on deep pages for
large repos. Qualify with `is:pr` for PRs and `is:issue` for issues. Paginate
until `len(items) >= total_count` or a short page, deduplicating by `node_id`.
Works unauthenticated (public repo); set `GH_TOKEN` to raise rate limits.

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-github-pulse-report/scripts")
from utils import run, validate_report

# Parameters come from the task instruction only.
report = run(
    owner="cli",
    repo="cli",
    start="2024-12-01",
    end="2024-12-31",
    out_path="/app/report.json",
)
print(report)

ok, errors = validate_report("/app/report.json")
print("VALID" if ok else f"INVALID: {errors}")
assert ok, errors
```

## Helper API (small, independently testable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-github-pulse-report/scripts")
from utils import (
    search_items,      # (owner, repo, kind, start, end, token) -> [item]
    pr_metrics,        # (items, start_dt, end_dt) -> pr dict
    issue_metrics,     # (items, start_dt, end_dt) -> issue dict
    _day_bounds,       # (start, end) -> (start_dt, end_dt) aware UTC
    validate_report,   # (path) -> (ok, errors)
)
```

## Notes / pitfalls
- The `issues` list endpoint returns PRs too; the Search API `is:issue` qualifier
  excludes them, so no manual `pull_request` key filtering is needed.
- Do NOT rely on the list endpoint `created=` range param — it is ignored and
  deep `page=` pagination returns 422 on large repos.
- Keep `avg_merge_days` at full precision internally; round only the final mean.
- A PR/issue created in the window but closed later still counts in the creation
  cohort but NOT in `resolved_bugs` (which requires `closed_at` in the window).
