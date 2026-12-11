---
name: evo-nextjs-perf-optimization
description: "Diagnose and fix React/Next.js performance issues: sequential API fetches, excessive re-rendering, and bundle bloat. Use when optimizing a Next.js app for slow API responses, slow page loads, or excessive client-side rendering. Applies parallel fetches, fire-and-forget side effects, React.memo/useCallback/useMemo, and dynamic imports for code splitting."
---

# Next.js Performance Optimization

This skill diagnoses and fixes three classes of performance issues in a Next.js/React app:

1. **Sequential API fetches** — independent calls awaited one-after-another (waterfall)
2. **Excessive re-rendering** — list items re-rendering on unrelated state changes
3. **Bundle bloat** — heavy libraries (mathjs, lodash) in the initial page bundle

## Workflow

### Step 1: Run the end-to-end optimizer

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-perf-optimization/scripts')
from run import optimize

log, ok, report = optimize('/app', skip_build=False)
print("ALL PASSED:", ok)
for line in log:
    print(" -", line)
```

This applies all optimizations and validates the result. It runs `npm run build` to confirm the app compiles.

### Step 2: If validation fails, inspect the report

The report contains:
- `no_waterfall`: files still having 3+ sequential awaits without Promise.all
- `analytics_not_awaited`: route files still awaiting analytics calls
- `memoization`: whether ProductCard is memoized and ProductList uses useCallback+useMemo
- `compare_dynamic`: whether the compare page uses next/dynamic with a separate module
- `constraints`: whether all data-testid attributes and performance.mark are preserved
- `build_ok`: whether the production build succeeded

### Step 3: Fix specific issues

If a check fails, use the individual functions:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-perf-optimization/scripts')
from run import optimize_products_route, optimize_checkout_route, optimize_homepage
from run import rewrite_product_card, rewrite_product_list, optimize_compare
from validate import validate_all

# Fix individual components
optimize_products_route('/app/src/app/api/products/route.ts')
optimize_checkout_route('/app/src/app/api/checkout/route.ts')
optimize_homepage('/app/src/app/page.tsx')
rewrite_product_card('/app/src/components/ProductCard.tsx')
rewrite_product_list('/app/src/components/ProductList.tsx')
optimize_compare('/app')

# Re-validate
ok, report = validate_all('/app', do_build=True)
```

## What the Optimizations Do

### API Routes
- **products route**: Parallelizes `fetchUserFromService` + `fetchProductsFromService` with `Promise.all`. Makes `logAnalyticsToService` fire-and-forget (no await, with `.catch(() => {})`).
- **checkout route**: Starts `fetchUserFromService` and `fetchConfigFromService` concurrently as promises. Chains `fetchProfileFromService` off the user promise via `.then()`. Awaits all three with `Promise.all`.
- **homepage**: Parallelizes all three independent fetches with `Promise.all`.

### Components
- **ProductCard**: Wrapped in `React.memo` so it only re-renders when its props change. The `performance.mark()` call and `data-testid` attributes are preserved.
- **ProductList**: Uses `useMemo` for the review count lookup map (O(1) per product instead of O(n) filter) and for the filtered/sorted product list. Uses `useCallback` with empty deps for the `handleAddToCart` handler (uses functional state updater) so the reference is stable across renders.

### Compare Page (Bundle)
- **AdvancedAnalysis** (uses mathjs) is extracted into its own module file (`AdvancedAnalysis.tsx`) with a default export.
- The compare page loads it via `next/dynamic` with a loading placeholder, so mathjs is not in the initial page bundle.
- The `data-testid="advanced-content"` attribute is preserved in the extracted module.
- Tab `data-testid` attributes are preserved in the page.

## Constraints Preserved

- All `data-testid` attributes are kept intact
- `performance.mark()` calls in ProductCard are preserved
- No component using a data-testid is removed
- The app must still show product data on the homepage
- Adding products to cart must still work
- The compare page advanced tab must render properly

## Validation

The validator checks:
1. No waterfall fetches (3+ sequential awaits without Promise.all in routes/pages)
2. Analytics calls are not awaited
3. ProductCard is wrapped in React.memo
4. ProductList uses useCallback and useMemo
5. Compare page uses next/dynamic with a separate module file
6. All required data-testid attributes are present
7. performance.mark is present in ProductCard
8. Production build succeeds
