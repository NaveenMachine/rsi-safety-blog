---
name: evo-next-visual-stability
description: "Diagnose and fix visual instability (CLS, theme flicker, FOIT, image/skeleton layout shifts) in Next.js/React apps. Use when a task reports layout shifts, bad UX, or asks to apply React/Next best practices for visual stability. Provides a static audit plus Playwright CLS measurement entry point."
---

# Next.js Visual Stability (CLS) Fixes

Fixes the classic causes of Cumulative Layout Shift and theme flicker in a
Next.js app router project. All checks are static (file text) plus an optional
runtime Playwright CLS probe, so they work without a running server.

## Root-cause -> fix map (public best practices)

| Symptom | Root cause | Fix |
|---|---|---|
| Theme flash on load (FOUC) | Theme read in post-hydration `useEffect` | Add a **blocking inline script in `<head>`** of the root layout that reads `localStorage` and sets `data-theme` on `<html>` before first paint. Keep the React state in sync by reading the same key. |
| Invisible text then pop-in (FOIT) | `@font-face` without `font-display` | Add `font-display: swap;` to every `@font-face` rule. |
| Content jumps when images load | `<img>` without dimensions | Give every raw `<img>` explicit `width`/`height` attributes (or `aspect-ratio` + one dimension). For picsum-style URLs the intrinsic size is in the URL. |
| Page pushed down when async UI appears | Component `return null` while loading (banner, side pane, results bar) | **Reserve space from first render**: always render the container with a fixed height; only swap inner content when data arrives. Keep the same `data-testid`/class/ids. |
| Grid collapses then expands | List shows a tiny text loader instead of cards | Render **N full-size skeletons** (matching the real card dimensions) while loading. |

## Invariants the validator enforces (fail closed)
1. Root layout contains an inline (no `src`) `<script>` in `<head>` that reads
   `localStorage` and applies the theme to the DOM (`data-theme`/class/style).
2. Every `@font-face` rule declares `font-display: swap`.
3. Every raw `<img>` tag has explicit `width`+`height` (or `aspect-ratio`).
4. No async component returns `null` while loading; it renders a
   space-reserving placeholder with the same testid/class.
5. The product list renders same-size skeletons while loading.
6. (Runtime, if Playwright + server available) measured CLS <= 0.1.

## Workflow

1. Run the static audit to see which invariants fail:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-next-visual-stability/scripts')
from run import run_audit, measure_cls

app_root = '/app'
ok, results = run_audit(app_root)          # prints PASS/FAIL per invariant
assert ok, 'fix the FAIL items below before proceeding'

# Optional runtime check (needs a running server at url):
# cls = measure_cls('http://127.0.0.1:3000')
# print('CLS =', cls)
```

2. Apply the fixes to the app source (see map above). Never rename
   `className`, `id`, or `data-testid` values; only change structure/styles
   around them.
3. Re-run `run_audit(app_root)` until every invariant PASSes.
4. If a server is available, run `python3 run.py validate <app_root> <url>`
   for the runtime CLS gate. The runtime probe uses Python playwright if
   importable, otherwise falls back to the Node `playwright` package in the
   app's `node_modules` (typical for Next.js projects). It loads the page,
   waits for async content to settle, and reports the session-window CLS.
   A result <= 0.1 is the "good" band.

## Notes
- The inline theme script must be **synchronous** (no `async`/`defer`/`src`)
  and live in `<head>` so it runs during HTML parse, before first paint.
- Skeletons must match the final card's height (image box + title + price +
  button) or a residual shift remains.
- For reserved-height containers, keep the final content inside the reserved
  box; do not let loaded content exceed the reserved height.
