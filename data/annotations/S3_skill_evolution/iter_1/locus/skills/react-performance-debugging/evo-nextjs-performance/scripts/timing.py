"""End-to-end timing of HTTP routes to prove the critical path is short.

Structural checks (Promise.all / memo / dynamic import) are NOT performance
tests. This module measures actual response time over multiple requests so a
waterfall that still behaves like a waterfall fails validation.
"""
import json
import statistics
import time
import urllib.request
import urllib.error


def _one(url, method='GET', body=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode() if not isinstance(body, (bytes, bytearray)) else body
        hdrs.setdefault('Content-Type', 'application/json')
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = resp.read()
            status = resp.status
    except urllib.error.HTTPError as e:
        payload = e.read()
        status = e.code
    dt = (time.perf_counter() - t0) * 1000.0
    return dt, status, payload


def measure_route(url, method='GET', body=None, headers=None, n=5, warmup=1):
    """Measure a route n times (plus warmup). Returns timing stats in ms."""
    samples = []
    last_status = None
    last_payload = None
    for i in range(warmup + n):
        dt, status, payload = _one(url, method, body, headers)
        last_status, last_payload = status, payload
        if i >= warmup:
            samples.append(dt)
    samples.sort()
    return {
        'url': url,
        'method': method,
        'n': n,
        'min_ms': round(min(samples), 1),
        'max_ms': round(max(samples), 1),
        'median_ms': round(statistics.median(samples), 1),
        'mean_ms': round(statistics.mean(samples), 1),
        'p95_ms': round(samples[int(0.95 * (len(samples) - 1))], 1) if len(samples) > 1 else round(samples[0], 1),
        'status': last_status,
        'sample_payload': last_payload[:400] if last_payload else b'',
    }


def assert_below_budget(result, budget_ms, label=""):
    """Return (ok, message). ok is False when the median exceeds budget."""
    ok = result['median_ms'] <= budget_ms
    return ok, (label or result['url']) + ' median ' + str(result['median_ms']) + 'ms ' + ('<=' if ok else '>') + ' budget ' + str(budget_ms) + 'ms'


if __name__ == "__main__":
    import sys
    url = sys.argv[1]
    method = sys.argv[2] if len(sys.argv) > 2 else 'GET'
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    r = measure_route(url, method=method, n=n)
    print(json.dumps({k: (v.decode('utf-8', 'replace') if isinstance(v, bytes) else v) for k, v in r.items()}, indent=2))
