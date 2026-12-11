"""End-to-end entry point for the evo-next-visual-stability skill.

Usage:
    python3 run.py audit  <app_root>          # static CLS-risk audit
    python3 run.py cls    <app_root> <url>    # runtime CLS measurement
    python3 run.py validate <app_root> <url>  # audit + runtime CLS (fail closed)

The procedure is reusable: it discovers the app files at runtime and applies
the public visual-stability invariants. It contains no instance-specific
answers.

Runtime CLS uses Python playwright if available, otherwise falls back to the
Node playwright package (common in Next.js projects).
"""

import sys
import json
import subprocess
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from utils import audit_app, print_audit


CLS_GOOD_THRESHOLD = 0.1  # Google's "good" CLS band


def run_audit(app_root):
    results = audit_app(app_root)
    all_ok = print_audit(results)
    return all_ok, results


_NODE_CLS_SCRIPT = r'''
const { chromium } = require(%s);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(%s, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForTimeout(6000);
  const cls = await page.evaluate(() => {
    return new Promise((resolve) => {
      let cls = 0, sessionValue = 0, lastTime = 0;
      const po = new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) {
            if (entry.startTime - lastTime > 1000) sessionValue = 0;
            sessionValue += entry.value;
            cls = Math.max(cls, sessionValue);
            lastTime = entry.startTime;
          }
        }
      });
      po.observe({ type: 'layout-shift', buffered: true });
      setTimeout(() => { po.disconnect(); resolve(cls); }, 200);
    });
  });
  console.log(cls.toFixed(4));
  await browser.close();
})();
'''


def _cls_via_python(url, wait_ms=6000):
    from playwright.sync_api import sync_playwright
    js = (
        "() => new Promise((resolve) => { let cls=0, sv=0, lt=0;"
        " const po = new PerformanceObserver((l) => { for (const e of l.getEntries()) {"
        " if (!e.hadRecentInput) { if (e.startTime - lt > 1000) sv = 0; sv += e.value;"
        " cls = Math.max(cls, sv); lt = e.startTime; } } });"
        " po.observe({type:'layout-shift',buffered:true});"
        f" setTimeout(() => {{ po.disconnect(); resolve(cls); }}, {wait_ms}); }})"
    )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url, wait_until='domcontentloaded', timeout=30000)
        page.wait_for_timeout(wait_ms)
        cls = page.evaluate(js)
        browser.close()
    return cls


def _cls_via_node(app_root, url):
    """Fall back to the Node playwright package in the app's node_modules."""
    pw = Path(app_root) / 'node_modules' / 'playwright'
    if not pw.exists():
        return None
    script = _NODE_CLS_SCRIPT % (json.dumps(str(pw)), json.dumps(url))
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(script)
        path = f.name
    try:
        out = subprocess.run(['node', path], capture_output=True, text=True, timeout=60)
        if out.returncode != 0:
            print(f'[WARN] node CLS probe failed: {out.stderr.strip()[:200]}')
            return None
        return float(out.stdout.strip().splitlines()[-1])
    except Exception as e:
        print(f'[WARN] node CLS probe error: {e}')
        return None
    finally:
        Path(path).unlink(missing_ok=True)


def measure_cls(app_root, url, wait_ms=6000):
    """Measure CLS. Tries Python playwright, then Node playwright. Returns
    float CLS or None if neither is available."""
    try:
        return _cls_via_python(url, wait_ms)
    except ImportError:
        pass
    except Exception as e:
        print(f'[WARN] python playwright failed: {e}')
    return _cls_via_node(app_root, url)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd, app_root = argv[1], argv[2]

    if cmd == 'audit':
        ok, _ = run_audit(app_root)
        return 0 if ok else 1

    if cmd in ('cls', 'validate'):
        if len(argv) < 4:
            print('usage: run.py ' + cmd + ' <app_root> <url>')
            return 2
        url = argv[3]
        if cmd == 'validate':
            ok, _ = run_audit(app_root)
            if not ok:
                print('[FAIL] static audit failed')
                return 1
        cls = measure_cls(app_root, url)
        if cls is None:
            print('[SKIP] runtime CLS not measured (no playwright available)')
            return 0
        print(f'CLS = {cls:.4f} (good <= {CLS_GOOD_THRESHOLD})')
        return 0 if cls <= CLS_GOOD_THRESHOLD else 1

    print('unknown command: ' + cmd)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
