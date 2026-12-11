---
name: evo-nextjs-visual-stability
description: "Diagnose and fix Cumulative Layout Shift (CLS) and visual-instability issues (theme flicker/FOUC, FOIT, image layout shift, async content insertion) in a Next.js + React app. Use when a web app has layout shifts, flashing themes, invisible text during font load, or content that jumps as it loads. Provides an end-to-end fixer and a validator over the project source tree."
---

# Next.js Visual Stability (CLS) Fixer

This skill fixes the root causes of visual instability in a Next.js/React app:

1. **Theme flicker (FOUC)** — saved theme applied only in a post-hydration `useEffect`,
   so the user sees the wrong theme flash. Fix: a **blocking inline script** in the
   root layout that reads `localStorage` and sets `data-theme` on `<html>` before first paint.
2. **FOIT (invisible text)** — `@font-face` with no `font-display`, so the browser hides
   text while the font downloads. Fix: add `font-display: swap;`.
3. **Image layout shift** — `<img>` with no `width`/`height`, so the browser reserves zero
   space until the image loads. Fix: add explicit `width`/`height` attributes (derived from
   the product image URLs in the data file).
4. **Async content insertion** — banners / side pane / results bar that `return null` while
   loading and then push everything down. Fix: render a **space-occupying placeholder**
   (`visibility:hidden`, fixed `minHeight`) instead of `null`.
5. **Skeleton mismatch** — the product list shows a one-line "Loading..." text while the
   real grid is many rows tall. Fix: render a grid of `ProductSkeleton` cards matching the
   final layout.

## Usage (fresh-agent example)

The first block below is runnable as-is after adapting `PROJECT_ROOT` to the actual app path.
It imports the skill's end-to-end entry point, applies every fix, then validates the result.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-visual-stability/scripts')
from stability import run_fixes, validate

PROJECT_ROOT = '/app'          # path to the Next.js project (contains src/)

result = run_fixes(PROJECT_ROOT)
print('modified:', result['modified'])
print('skipped :', result['skipped'])

report = validate(PROJECT_ROOT)
print('validate:', report)
assert report['passed'], 'Fixes incomplete: ' + '; '.join(report['issues'])
```

## Module API (`scripts/stability.py`)

All functions are small and independently testable. `run_fixes` and `validate` are the
orchestration entry points.

| Function | Purpose |
|---|---|
| `build_inline_theme_script()` | Returns the blocking inline theme-application script. |
| `inject_inline_theme_script(src)` | Injects the inline script into a layout's `<html>`; idempotent. |
| `add_font_display_swap(css)` | Adds `font-display: swap;` to `@font-face` rules lacking it. |
| `parse_image_dimensions_from_url(url)` | Parses `W/H` from a `.../seed/N/W/H` URL. |
| `add_image_dimensions(src, products_json)` | Adds `width`/`height` to `<img>` from the data file. |
| `ensure_space_reservation(src, testid, min_height)` | Replaces `return null` with a hidden fixed-height placeholder. |
| `ensure_skeleton_match(src, per_page=15)` | Replaces the loading text with a `ProductSkeleton` grid. |
| `ensure_resultsbar_reservation(src)` | Replaces the results bar's `return null` with a hidden placeholder. |
| `run_fixes(project_root)` | **End-to-end**: applies all fixes over the project `src/` tree. |
| `validate(project_root)` | **Validator**: reopens files and checks every invariant; returns `{passed, issues}`. |

## Invariants the validator enforces

- `layout.tsx` contains an inline script using `localStorage.getItem` + `data-theme` via
  `dangerouslySetInnerHTML` (executes before first paint).
- `globals.css` `@font-face` declares `font-display: swap`.
- `ProductCard.tsx` `<img>` has both `width=` and `height=` attributes.
- `Banner.tsx`, `LateBanner.tsx`, `SidePane.tsx`, `ResultsBar.tsx` each render a
  `visibility:hidden` space-reserving placeholder instead of `null`.
- `ProductList.tsx` renders `<ProductSkeleton>` cards while loading.

## Notes for the next agent

- **Do not change** existing `className`, `id`, or `data-testid` values — tests rely on them.
  The fixes only add attributes/elements or swap a `null` early-return for a placeholder that
  reuses the same `data-testid`.
- The `run_fixes`/`validate` pair is idempotent: re-running on an already-fixed tree is safe.
- Dimensions are derived at runtime from the supplied `products.json` (never hard-coded), so
  the skill stays correct if the image size or data file changes.
- Minimum placeholder heights are heuristic (banner 120px, late banner 160px, side pane 400px,
  results bar 52px). Tune them to the real component heights if the layout is known.
