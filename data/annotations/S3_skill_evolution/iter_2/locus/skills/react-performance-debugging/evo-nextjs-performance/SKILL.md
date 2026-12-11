---
name: evo-nextjs-performance
description: "Optimize Next.js/React e-commerce apps for performance: parallelize API fetches, fire-and-forget non-critical calls, memoize components (React.memo/useCallback/useMemo), reduce bundle size via direct imports and dynamic code splitting. Use when fixing slow API routes, excessive re-rendering, or bundle bloat in Next.js apps."
---

# Next.js Performance Optimization Skill

Optimize a Next.js e-commerce app by fixing three categories of performance problems:
1. **API route optimization** — parallelize independent fetches, fire-and-forget non-critical calls
2. **Excessive rendering** — React.memo + useCallback + useMemo on list components
3. **Bundle size reduction** — direct imports over barrels, dynamic imports for tab-gated heavy components

## Workflow

### Step 1: Run the end-to-end optimizer

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-performance/scripts')
from optimize import run_optimization, validate_optimization

# Run all optimizations on the app
run_optimization('/app')

# Validate the optimized app (builds and checks invariants)
result = validate_optimization('/app')
print(result)
```

### Step 2: Verify the build succeeds

```bash
cd /app && npx next build
```

### Step 3: Verify runtime invariants

- Homepage shows product data (server component fetches products)
- Add-to-cart works (client state updates, cart count changes)
- Compare page advanced tab renders with `data-testid="advanced-content"`
- `performance.mark()` calls preserved in ProductCard
- No `data-testid` attributes removed or modified

## Optimization Rules

### API Routes

**Sequential → Parallel**: When a route handler awaits multiple independent service calls sequentially, replace with `Promise.all`. Dependent calls (needing a prior result) must be chained off the prerequisite promise, not placed in the same `Promise.all`.

**Fire-and-forget**: Non-critical side effects (analytics, telemetry) that don't affect the response must NOT be awaited. Call them without `await` and attach a `.catch()` to prevent unhandled rejection.

### Component Memoization

Apply all three together — using only one is ineffective:

1. **React.memo** on list-item components (e.g., ProductCard) to skip re-renders when props unchanged
2. **useCallback** on handler props passed to memoized children (empty deps array when using functional state updaters)
3. **useMemo** on derived data (filtered/sorted lists) and lookup structures (review count maps) to avoid recomputation on every render

### Bundle Size

**Barrel → Direct imports**: Replace `import { x, y } from 'lodash'` with `import x from 'lodash/x'` and `import y from 'lodash/y'`. Verify each subpath exists in `node_modules/lodash/` before using.

**Dynamic imports for tab-gated components**: Move heavy tab content into a separate file, then load with `next/dynamic`. The component MUST be in its own module file for the code split to take effect. Use a `loading` placeholder.

## Critical Constraints

- NEVER remove or modify `data-testid` attributes
- NEVER remove `performance.mark()` calls from ProductCard
- NEVER remove components that use `data-testid`
- Keep `export const dynamic = 'force-dynamic'` where present (data freshness required)
- Do not cache API responses when real-time data is required
