---
name: evo-nextjs-performance-optimization
description: "Optimize Next.js/React e-commerce apps for performance: fix sequential API fetches (Promise.all), fire-and-forget analytics, React.memo/useCallback/useMemo for excessive re-renders, and dynamic imports for bundle size reduction. Use when fixing slow Next.js apps, API route waterfalls, or large bundle issues."  
---

# Next.js Performance Optimization

This skill fixes common performance issues in Next.js/React applications:
1. **Sequential API fetches** → parallel with `Promise.all`
2. **Awaited non-critical operations** → fire-and-forget
3. **Excessive re-renders** → `React.memo` + `useCallback` + `useMemo`
4. **Bundle bloat** → dynamic imports for heavy libraries

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-performance-optimization/scripts')
from apply_fixes import apply_all_fixes
from validate import validate_project

# Apply all fixes
results = apply_all_fixes('/app')
for name, applied in results.items():
    print(f'{name}: {"APPLIED" if applied else "SKIPPED"}')

# Validate
passed = validate_project('/app')
print(f'Validation: {"PASS" if passed else "FAIL"}')
```

## What Each Fix Does

### 1. Homepage: Sequential → Parallel Fetches
Server component fetches user, products, reviews sequentially. Each `await` blocks the next. Fix: `Promise.all` dispatches all three concurrently.

### 2. API Routes: Parallel + Fire-and-Forget
- `/api/products`: user + products fetched in parallel, analytics is fire-and-forget (not awaited)
- `/api/checkout`: user + config start concurrently, profile chains off user promise via `.then()`

### 3. ProductCard: React.memo
Wraps component in `memo()` so it skips re-rendering when props are referentially equal. Preserves `performance.mark()` and `data-testid`.

### 4. ProductList: useCallback + useMemo
- `handleAddToCart` wrapped in `useCallback([], [])` for stable reference
- `filteredProducts` wrapped in `useMemo` to avoid recomputation
- `reviewCountMap` precomputed with `useMemo` for O(1) lookup

### 5. Compare Page: Dynamic Import
- `AdvancedAnalysis` extracted to separate file (`AdvancedAnalysis.tsx`)
- Loaded via `next/dynamic` so mathjs (~600KB) only loads when Advanced tab is clicked
- `data-testid="advanced-content"` preserved in the separate component

## Key Constraints
- Never modify or remove `data-testid` attributes
- Never remove `performance.mark()` calls from ProductCard
- Dynamic import requires the component in a **separate file** for code splitting
- Fire-and-forget only for non-critical side effects (analytics), never for data needed by response
