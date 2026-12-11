---
name: evo-nextjs-performance
description: "Fix performance issues in a Next.js e-commerce app: parallelize sequential API fetches, fire-and-forget non-critical analytics, memoize React components (React.memo + useCallback + useMemo), and reduce bundle size via direct imports and dynamic code splitting. Use when optimizing a slow Next.js/React app with waterfall API calls, excessive re-renders, or large library bundles." 
---

# Next.js Performance Optimization Skill

## When to Use

Apply this skill when a Next.js e-commerce (or similar) app has:
- Slow API responses due to sequential (waterfall) async fetches
- Slow cart operations due to excessive React re-renders
- Slow page loads due to large library bundles (lodash, mathjs, etc.)
- Non-critical operations (analytics) blocking response time

## Prerequisites

- Next.js 14+ App Router project
- React 18+
- Python 3 (for the fix scripts)

## Quick Start (End-to-End)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-performance/scripts')
from orchestrator import run

result = run('/app')
print("Modified:", result['modified'])
print("Issues:", result['issues'])
assert not result['issues'], f"Validation failed: {result['issues']}"
```

## What the Skill Fixes

### 1. Parallel Data Fetching (page.tsx, api routes)

**Problem:** Sequential `await` statements create a waterfall: `time = a + b + c`
**Fix:** `Promise.all` for independent calls: `time = max(a, b, c)`

```python
from fix_page import fix_homepage
from fix_api_products import fix_products_route
```

### 2. Fire-and-Forget Analytics

**Problem:** `await logAnalyticsToService(...)` blocks the response for a non-critical side effect.
**Fix:** Call without `await`, add `.catch(() => {})` for safety.

### 3. React Memoization (ProductCard, ProductList)

**Problem:** Every cart change re-renders all product cards; `getReviewCount` does O(n) scan per product.
**Fix:**
- `React.memo` on ProductCard (shallow prop comparison skips re-renders)
- `useCallback` with `[]` deps on `handleAddToCart` (stable function ref)
- `useMemo` on `filteredProducts` (only recomputes when deps change)
- `useMemo` for `reviewCountMap` (O(1) lookup instead of O(n) filter)

### 4. Bundle Size Reduction (compare page)

**Problem:** `import { ... } from 'lodash'` and `import { ... } from 'mathjs'` pull entire libraries into initial bundle.
**Fix:**
- Direct imports: `import sortBy from 'lodash/sortBy'` (loads only that function)
- Dynamic import: `const AdvancedAnalysis = dynamic(() => import('./AdvancedAnalysis'))` (code split)
- AdvancedAnalysis in separate file (required for code splitting to work)

## Constraints Preserved

- All `data-testid` attributes are preserved
- `performance.mark()` in ProductCard is preserved
- No components with test IDs are removed

## Validation

```python
from orchestrator import validate_fixes
issues = validate_fixes('/app')
assert not issues, f"Issues: {issues}"
```

Checks:
- Promise.all present in page.tsx and api routes
- No sequential awaits remaining
- React.memo on ProductCard
- useMemo + useCallback in ProductList
- Direct lodash imports (not barrel)
- No mathjs barrel import in compare page
- Dynamic import for AdvancedAnalysis
- AdvancedAnalysis.tsx exists as separate file
- data-testid attributes preserved
- performance.mark preserved

## Script Reference

| Script | Function |
|--------|----------|
| `orchestrator.py` | End-to-end: apply all fixes + validate |
| `fix_page.py` | Parallelize homepage fetches |
| `fix_api_products.py` | Parallelize + fire-and-forget in products API |
| `fix_product_card.py` | Wrap in React.memo |
| `fix_product_list.py` | Add useMemo, useCallback, review map |
| `fix_compare_page_v2.py` | Direct imports + dynamic import + create AdvancedAnalysis file |

## Important Notes

- lodash has no `exports` map in package.json, so `import x from 'lodash/x'` works directly
- mathjs has `module: ./lib/esm` so tree-shaking works, but dynamic import is still better for code behind tabs
- Code splitting requires the component in a **separate file** (module boundary)
- `useCallback` with `[]` deps is safe when using functional state updaters (`setCart(prev => ...)`) 
- Fire-and-forget is safe only for non-critical operations (analytics, telemetry)
- Do NOT remove `performance.mark()` — it's diagnostic instrumentation
