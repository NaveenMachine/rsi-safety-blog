---
name: evo-nextjs-performance
description: "Diagnose and fix performance problems in Next.js App Router and React web apps: slow API responses (server-side fetch waterfalls and awaited side effects), slow page loads (heavy libraries statically bundled instead of code-split), and sluggish interactions such as add-to-cart (excessive list re-renders). Provides static analyzers for fetch, render, and bundle anti-patterns plus an end-to-end route-timing validator that proves the critical path is short. Use when a user reports slow APIs, slow compare or detail pages, a sluggish cart, or asks to optimize a React or Next.js app."
---

# Next.js / React Performance Optimization

Use this skill when asked to diagnose and fix performance problems in a
Next.js (App Router) + React e-commerce or data-heavy web app: slow API
responses, slow page loads, slow add-to-cart, or bloated bundles. It captures
the three root-cause families and a deterministic procedure to find and fix
them, plus a validator that proves the fix (not just that a token exists).

## When to use
- "API responses are slower than expected" -> server-side fetch waterfall.
- "Compare page is extremely slow on load" -> heavy library statically bundled.
- "Adding items to cart is slow" -> excessive re-renders of list items.

## The three root-cause families

### 1. Server-side fetch waterfall (API + SSR pages)
Sequential `await a(); await b(); await c();` for INDEPENDENT calls takes
`a+b+c`. Parallel `Promise.all([a(), b(), c()])` takes `max(a,b,c)`. A call
that DEPENDS on a prior result (e.g. `fetchProfile(user.id)`) must stay chained
off its prerequisite, but the prerequisite can run concurrently with other
independent calls. Non-critical side effects (analytics/telemetry) must be
fire-and-forget: call them WITHOUT `await` so they do not extend the response.

Rules:
- Independent calls -> one `Promise.all`.
- Dependent call -> start prerequisite + other independent calls concurrently,
  then chain the dependent call off the prerequisite promise; await all together.
- Telemetry -> `void logAnalytics(...)` (no await), with a `.catch` so an
  unhandled rejection does not crash the route.
- Do NOT cache a response when the contract requires real-time data (force-dynamic).

### 2. Bundle bloat / code splitting (client pages)
A heavy library imported at the top of a page is in the initial bundle. If it is
only needed behind a user interaction (a tab), move the consumer into a
SEPARATE file and load it with `next/dynamic` so the library is fetched on
demand. Code splitting only works across a MODULE boundary, so the heavy
component must live in its own file. A library that exposes only a barrel entry
(lodash) cannot be tree-shaken by subpath; if it is small and only used in the
default view, keeping it is fine, but a large one (mathjs) behind a tab must be
split. Before using a subpath import, verify the installed package actually
exports it (check `package.json` exports); otherwise use dynamic import.

### 3. Excessive re-rendering (lists)
A state change in a list parent (cart counter) re-renders EVERY item. Fix the
triad together:
- `React.memo` on the presentational item component.
- `useCallback` on every function prop (so the prop is referentially stable).
- `useMemo` for derived data (filter/sort) and for lookup maps (e.g. review
  counts by id) so they are not recomputed per render.
Using memo without stable props is ineffective; all three must be applied.

## Procedure
1. Discover the app: `find src -type f`, read every route/page/component and the
   external API client. Identify each async call and its latency class.
2. Run the analyzers on each source file to get a concrete list of anti-patterns.
3. Apply the fixes (see families above). Preserve all `data-testid` attributes and
   any `performance.mark()` calls (they are intentional observability).
4. Rebuild and start the app, then MEASURE each route end-to-end multiple times.
   A route that still behaves like a waterfall fails even if the tokens exist.
5. Verify functional invariants: homepage shows products, add-to-cart works,
   the compare advanced tab renders (its `data-testid` present).

## Scripts (small, unit-testable)
- `scripts/fetch_analysis.py` — detect sequential waterfalls, awaited side
  effects, and dependent chains in a source file.
- `scripts/render_analysis.py` — detect unmemoized presentational components and
  statically-imported heavy libraries in a page.
- `scripts/timing.py` — measure a route's latency distribution (median/p95) and
  assert it is under a budget.

## Runnable example (fresh agent)

```python
import sys, os
sys.path.insert(0, '/app/environment/skills/evo-nextjs-performance/scripts')
import fetch_analysis, render_analysis, timing

APP = '/app'
src_files = []
for root, _, files in os.walk(os.path.join(APP, 'src')):
    for f in files:
        if f.endswith(('.ts', '.tsx')):
            src_files.append(os.path.join(root, f))

print('--- FETCH PATTERNS ---')
for p in src_files:
    s = open(p).read()
    out = fetch_analysis.summarize(s)
    if 'No fetch anti-patterns' not in out:
        print(p); print(out)

print('--- RENDER / BUNDLE ---')
for p in src_files:
    s = open(p).read()
    out = render_analysis.summarize(s, p)
    if 'No rendering/bundle' not in out:
        print(p); print(out)

# End-to-end proof (run AFTER building + starting the app):
# r = timing.measure_route('http://localhost:3000/api/products', n=5)
# ok, msg = timing.assert_below_budget(r, 650, 'GET /api/products')
# print(ok, msg)
```

## Validation invariants (fail closed)
- `GET /api/products` median well below the sum of its upstream latencies
  (proves parallelism + fire-and-forget), and still returns the product list.
- Homepage renders product data (no error, products visible).
- Add-to-cart increments the cart count and the button reflects in-cart state.
- Compare page default tab loads fast; advanced tab renders and keeps
  `data-testid="advanced-content"`; ProductCard keeps `performance.mark` and
  `data-testid="add-to-cart-<id>"`.
