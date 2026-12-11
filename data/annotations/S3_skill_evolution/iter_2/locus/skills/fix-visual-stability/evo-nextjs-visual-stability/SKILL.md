---
name: evo-nextjs-visual-stability
description: "Fix visual stability issues (layout shifts, CLS, theme flicker, FOIT, image shifts) in Next.js/React e-commerce or web apps. Use when a Next.js app has components that cause layout shifts due to async content, missing image dimensions, font loading issues, or theme flicker from post-hydration state reads. Also includes creating missing API routes for data fetching."
---

# Next.js Visual Stability Fixer

This skill fixes Cumulative Layout Shift (CLS) and related visual stability issues in Next.js apps following React/Next.js best practices.

## Root Cause Categories and Fixes

### 0. Missing API Routes (Data Fetching)

**Problem**: Components fetch from API routes that don't exist, causing all data to fail to load. The app stays in loading state forever.

**Fix**: Create Next.js App Router API route handlers for each endpoint. Use the data files in the app (e.g., `/src/data/*.json`) as the data source.

```tsx
// src/app/api/products/route.ts
import { NextResponse } from 'next/server';
import products from '@/data/products.json';

export async function GET() {
  return NextResponse.json(products);
}
```

For each API endpoint, create a route handler that returns appropriate JSON data.

### 1. Dynamically Injected Content (Banners, SidePanels, Toolbars)

**Problem**: Components that return `null` while loading, then render content after an API fetch, push all surrounding content down.

**Fix**: Always render a space-occupying element with the same dimensions as the final content. NEVER return null for async components.

```tsx
// GOOD: always renders the same element with placeholder
return (
  <div data-testid="banner" className="...">
    {data ? data.text : <span className="animate-pulse">Loading...</span>}
  </div>
);
```

For full-width banners: keep the same py-XX padding so height is reserved.
For side panels: keep the same w-[XXXpx] width from the start.
For toolbars/results bars: keep the same py-XX height from the start.

**Critical**: Do NOT change any existing `className`, `id`, or `data-testid` attributes.

### 2. Images Without Dimensions

**Fix**: Add explicit `width` and `height` attributes. Use `className="w-full h-auto"` for responsive sizing.

```tsx
<img src={product.image} alt={product.name} width={400} height={300} className="w-full h-auto" />
```

### 3. Theme Flicker (FOUC) - TWO-PART FIX

**Fix A**: Add a blocking inline script in the `<head>` of the root layout:

```tsx
<html lang="en">
  <head>
    <script dangerouslySetInnerHTML={{
      __html: `try { var t = localStorage.getItem('theme'); if (t) document.documentElement.setAttribute('data-theme', t); } catch(e) {}`
    }} />
  </head>
  <body>...</body>
</html>
```

**Fix B**: Initialize the useState by reading the DOM attribute (set by the inline script):

```tsx
const [theme, setTheme] = useState<Theme>(() => {
  if (typeof window !== 'undefined') {
    const attr = document.documentElement.getAttribute('data-theme');
    if (attr === 'dark' || attr === 'light') return attr;
  }
  return 'light';
});
```

### 4. Font Loading (FOIT)

**Fix**: Add `font-display: swap` to every `@font-face` rule.

### 5. Skeleton Loaders Must Match Final Content

**Fix**: Use the existing skeleton component (or create one) that matches the final content's dimensions. Render the correct number of skeletons in the grid.

```tsx
{loading ? (
  Array.from({ length: perPage }, (_, i) => (
    <ProductSkeleton key={i} />
  ))
) : (
  products.map(p => <ProductCard key={p.id} product={p} />)
)}
```

### 6. ResultsBar / Toolbars Must Always Render

**Fix**: Always render the toolbar element. Show a loading placeholder when data isn't ready.

## Workflow

1. Read all component files in the app
2. Check for API routes - create them if missing (using data files from the app)
3. Identify every component that conditionally renders (returns null while loading)
4. Identify every `<img>` tag without width/height
5. Check the root layout for theme flicker (no inline script in head)
6. Check ThemeProvider for post-hydration state initialization
7. Check CSS for `@font-face` rules missing `font-display: swap`
8. Check if skeleton components are actually used during loading
9. Apply fixes while preserving ALL existing class names, ids, and data-testid attributes
10. Validate with the check script
11. Build the app to verify no syntax errors
12. Start the server and verify API endpoints work

## Validation

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-visual-stability/scripts')
from validate import validate_app

results = validate_app('/app')
for check_name, passed, detail in results:
    status = 'PASS' if passed else 'FAIL'
    print(f'[{status}] {check_name}: {detail}')
```

## Utility Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-visual-stability/scripts')
from validate import (
    check_no_null_returns,
    check_image_dimensions,
    check_theme_inline_script,
    check_theme_state_init,
    check_font_display,
    check_skeleton_usage,
    check_results_bar_always_renders,
    check_api_routes,
    validate_app,
)
```

## Key Constraints

- NEVER change existing `className`, `id`, or `data-testid` on any component
- NEVER remove existing functionality
- Preserve all API fetch logic and data flow
- All placeholder heights/widths must match the final rendered content dimensions
- Theme must be set BOTH via inline script (for CSS) AND via useState initializer (for React state)
- API routes must exist for all fetch endpoints used by components
