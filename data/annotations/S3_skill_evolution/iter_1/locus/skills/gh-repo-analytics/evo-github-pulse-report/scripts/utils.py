import json
import urllib.request
import urllib.parse
import time
from datetime import datetime, timedelta, timezone


def _fetch_with_retry(url, token=None, max_retries=5):
    """Fetch a single URL with retry logic for rate limits and errors."""
    for attempt in range(max_retries):
        req = urllib.request.Request(url)
        req.add_header('Accept', 'application/vnd.github.v3+json')
        req.add_header('User-Agent', 'github-pulse-report')
        if token:
            req.add_header('Authorization', 'token ' + token)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 403:
                # Rate limit - check reset time
                try:
                    reset_str = e.headers.get('X-RateLimit-Reset')
                    if reset_str:
                        reset_time = int(reset_str)
                        wait = max(reset_time - int(time.time()) + 2, 5)
                    else:
                        wait = 60
                except Exception:
                    wait = 60
                wait = min(wait, 120)
                print(f"  Rate limited, waiting {wait}s (attempt {attempt+1}/{max_retries})")
                time.sleep(wait)
            elif e.code in (422, 429, 500, 502, 503):
                wait = 2 ** attempt + 1
                print(f"  HTTP {e.code}, retrying in {wait}s (attempt {attempt+1}/{max_retries})")
                time.sleep(wait)
            else:
                raise RuntimeError(f"HTTP {e.code}: {e.reason}")
        except Exception as e:
            wait = 2 ** attempt + 1
            print(f"  Error: {e}, retrying in {wait}s (attempt {attempt+1}/{max_retries})")
            time.sleep(wait)
    raise RuntimeError(f"Failed after {max_retries} retries: {url}")


def fetch_search_issues(repo_owner, repo_name, start_str, end_str, token=None):
    """Fetch issues created in [start_str, end_str] using GitHub search API.
    
    Uses the search/issues API which avoids the cursor-pagination issue
    with the /issues endpoint for large datasets.
    """
    all_items = []
    seen_ids = set()
    page = 1
    q = f"repo:{repo_owner}/{repo_name} is:issue created:{start_str}..{end_str}"
    while True:
        params = {'q': q, 'per_page': '100', 'page': str(page)}
        url = 'https://api.github.com/search/issues?' + urllib.parse.urlencode(params)
        data = _fetch_with_retry(url, token)
        items = data.get('items', [])
        if not items:
            break
        for item in items:
            num = item.get('number')
            if num not in seen_ids:
                seen_ids.add(num)
                all_items.append(item)
        if len(items) < 100:
            break
        page += 1
    return all_items


def fetch_search_prs(repo_owner, repo_name, start_str, end_str, token=None):
    """Fetch PRs created in [start_str, end_str] using GitHub search API.
    
    Returns PR data with merged_at extracted from the pull_request subkey.
    """
    all_items = []
    seen_ids = set()
    page = 1
    q = f"repo:{repo_owner}/{repo_name} is:pr created:{start_str}..{end_str}"
    while True:
        params = {'q': q, 'per_page': '100', 'page': str(page)}
        url = 'https://api.github.com/search/issues?' + urllib.parse.urlencode(params)
        data = _fetch_with_retry(url, token)
        items = data.get('items', [])
        if not items:
            break
        for item in items:
            num = item.get('number')
            if num not in seen_ids:
                seen_ids.add(num)
                # Extract merged_at from pull_request subkey
                pr_sub = item.get('pull_request', {})
                item['merged_at'] = pr_sub.get('merged_at')
                all_items.append(item)
        if len(items) < 100:
            break
        page += 1
    return all_items


def parse_ts(ts_str):
    """Parse ISO 8601 timestamp to datetime in UTC. Returns None if ts_str is None."""
    if ts_str is None:
        return None
    ts_str = ts_str.replace('Z', '+00:00')
    return datetime.fromisoformat(ts_str)


def in_window(dt, start, end):
    """Check if datetime dt is in half-open interval [start, end)."""
    if dt is None:
        return False
    return start <= dt < end


def compute_pr_metrics(prs, start, end):
    """Compute PR metrics for the given time window.
    
    prs: list of PR dicts (from search API, with merged_at extracted)
    start, end: datetime objects (UTC) for the window
    Returns dict with total, merged, closed, avg_merge_days, top_contributor
    """
    cohort = []
    for pr in prs:
        created = parse_ts(pr.get('created_at'))
        if in_window(created, start, end):
            cohort.append(pr)
    
    total = len(cohort)
    
    merged_prs = []
    closed_unmerged = 0
    for pr in cohort:
        state = pr.get('state')
        merged_at = pr.get('merged_at')
        if state == 'closed':
            if merged_at is not None:
                merged_prs.append(pr)
            else:
                closed_unmerged += 1
    
    merged = len(merged_prs)
    closed = closed_unmerged
    
    durations = []
    for pr in merged_prs:
        created = parse_ts(pr['created_at'])
        merged_dt = parse_ts(pr["merged_at"])
        if created and merged_dt:
            delta = (merged_dt - created).total_seconds() / 86400.0
            durations.append(delta)
    
    avg_merge_days = round(sum(durations) / len(durations), 1) if durations else 0.0
    
    author_counts = {}
    for pr in cohort:
        user = pr.get('user')
        if user and user.get('login'):
            login = user['login']
            author_counts[login] = author_counts.get(login, 0) + 1
    
    if author_counts:
        top_contributor = sorted(author_counts.items(), key=lambda x: (-x[1], x[0]))[0][0]
    else:
        top_contributor = ""
    
    return {
        'total': total,
        'merged': merged,
        'closed': closed,
        'avg_merge_days': avg_merge_days,
        'top_contributor': top_contributor
    }


def compute_issue_metrics(issues, start, end):
    """Compute issue metrics for the given time window.
    
    issues: list of issue dicts from GitHub API
    start, end: datetime objects (UTC) for the window
    Returns dict with total, bug, resolved_bugs
    """
    cohort = []
    for issue in issues:
        if 'pull_request' in issue:
            continue
        created = parse_ts(issue.get('created_at'))
        if in_window(created, start, end):
            cohort.append(issue)
    
    total = len(cohort)
    
    bug_issues = []
    for issue in cohort:
        labels = issue.get('labels', [])
        is_bug = False
        for label in labels:
            name = label.get('name', '').lower()
            if 'bug' in name:
                is_bug = True
                break
        if is_bug:
            bug_issues.append(issue)
    
    bug = len(bug_issues)
    
    resolved_bugs = 0
    for issue in bug_issues:
        closed_at = parse_ts(issue.get('closed_at'))
        if in_window(closed_at, start, end):
            resolved_bugs += 1
    
    return {
        'total': total,
        'bug': bug,
        'resolved_bugs': resolved_bugs
    }


def generate_report(repo_owner, repo_name, start_str, end_str, output_path, token=None):
    """End-to-end: fetch data, compute metrics, write report.json.
    
    repo_owner, repo_name: e.g. 'cli', 'cli'
    start_str, end_str: ISO date strings like '2024-12-01', '2024-12-31'
    output_path: where to write report.json
    token: optional GitHub token
    """
    start = datetime.fromisoformat(start_str + 'T00:00:00+00:00')
    end_dt = datetime.fromisoformat(end_str + 'T00:00:00+00:00')
    end = end_dt + timedelta(days=1)
    
    # Fetch PRs using search API (avoids pagination issues)
    print(f"Fetching PRs for {repo_owner}/{repo_name}...")
    prs = fetch_search_prs(repo_owner, repo_name, start_str, end_str, token)
    print(f"  Fetched {len(prs)} PRs")
    
    # Fetch issues using search API
    print(f"Fetching issues for {repo_owner}/{repo_name}...")
    issues = fetch_search_issues(repo_owner, repo_name, start_str, end_str, token)
    print(f"  Fetched {len(issues)} issues")
    
    # Compute metrics
    pr_metrics = compute_pr_metrics(prs, start, end)
    issue_metrics = compute_issue_metrics(issues, start, end)
    
    report = {
        'pr': pr_metrics,
        'issue': issue_metrics
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2)
    
    print(f"Report written to {output_path}")
    return report


def validate_report(report_path):
    """Validate the report.json structure and types."""
    with open(report_path) as f:
        report = json.load(f)
    
    errors = []
    
    for key in ['pr', 'issue']:
        if key not in report:
            errors.append(f"Missing top-level key: {key}")
    
    pr = report.get('pr', {})
    for key, typ in [('total', int), ('merged', int), ('closed', int), ('avg_merge_days', (int, float)), ('top_contributor', str)]:
        if key not in pr:
            errors.append(f"Missing pr.{key}")
        elif not isinstance(pr[key], typ):
            errors.append(f"pr.{key} should be {typ}, got {type(pr[key])}")
    
    issue = report.get('issue', {})
    for key, typ in [('total', int), ('bug', int), ('resolved_bugs', int)]:
        if key not in issue:
            errors.append(f"Missing issue.{key}")
        elif not isinstance(issue[key], typ):
            errors.append(f"issue.{key} should be {typ}, got {type(issue[key])}")
    
    if errors:
        raise ValueError("Validation failed: " + '; '.join(errors))
    
    print("Report validation passed.")
    return report
