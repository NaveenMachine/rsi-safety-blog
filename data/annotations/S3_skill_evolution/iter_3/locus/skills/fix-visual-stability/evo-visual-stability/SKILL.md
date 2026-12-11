---
name: evo-visual-stability
description: "Diagnose and fix visual-instability / Cumulative Layout Shift (CLS) issues in a Next.js + React e-commerce (or similar) app. Use when a page has layout shifts, theme flicker (FOUC), FOIT from web fonts, images that jump when they load, or async components (banners, sidebars, toolbars) that push content around. Applies the standard best-practice fixes: a blocking inline theme script in the document head, font-display swap, explicit image dimensions, space-reserving placeholders for async null-returning components, and skeleton loaders for lists. Preserves all existing class names, ids, and data-testid attributes."
---

# Visual Stability (CLS) Fixer for Next.js + React

Fixes the classic causes of a janky, layout-shifting web experience while
**never changing existing class names, ids, or `data-testid`** (tests depend on
them). Every fix is derived from the live source at runtime; nothing is
hard-coded to one instance.

## The five root causes and their fixes

| Symptom | Root cause | Fix (best practice) |
|---|---|---|
| Theme flashes then snaps | Theme applied in a post-hydration `useEffect` | Blocking inline `<script>` in `<head>` that reads `localStorage` and sets `data-theme` on `<html>` **before first paint** |
| Text invisible until font loads (FOIT) | `@font-face` with no `font-display` | Add `font-display: swap;` so fallback text is always visible |
| Cards jump when images load | Raw `<img>` with no dimensions | Add explicit `width`/`height` (or aspect-ratio) so the browser reserves space |
| Whole page shifts when banner/sidebar/toolbar appears | Async component `return null` while loading | Always render a **space-reserving placeholder** (same box) instead of `null` |
| Grid jumps when products arrive | Tiny "Loading..." text instead of skeletons | Render N **skeleton cards** matching the real grid while loading |

## End-to-end workflow (runnable example)

This is the complete procedure. Adapt only `APP_ROOT` to the project path.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-visual-stability/scripts')
from utils import apply_visual_stability_fixes, validate_visual_stability

APP_ROOT = '/app'  # the Next.js project root (contains src/)

report = apply_visual_stability_fixes(APP_ROOT)   # image 400x300, 15 skeletons by default
print('Changed files:', report)

failures = validate_visual_stability(APP_ROOT)
if failures:
    print('VALIDATION FAILURES:')
    for f in failures:
        print('  -', f)
    raise SystemExit(1)
print('All visual-stability invariants pass.')
```

## Utility functions (scripts/utils.py)

- `theme_init_script()` -> the blocking inline `<script>` string.
- `ensure_theme_script_in_head(layout_src)` -> inserts it into `<head>` if absent.
- `ensure_font_display_swap(css_src)` -> adds `font-display: swap` to each `@font-face`.
- `ensure_img_dimensions(component_src, w, h)` -> adds width/height to raw `<img>`.
- `ensure_space_reserving(component_src, placeholder_class)` -> replaces `if(!x) return null;` with a space-reserving `<div>` that keeps the real `data-testid`.
- `ensure_skeleton_loading(list_src, skeleton_component, count)` -> renders N skeletons while loading.
- `apply_visual_stability_fixes(app_root, ...)` -> orchestrates all of the above over the discovered project.
- `validate_visual_stability(app_root)` -> reopens files and fails closed on any missing invariant.

## Invariants the validator enforces

1. Root layout `<head>` contains an inline script referencing `localStorage` and `data-theme`.
2. Every `@font-face` declares `font-display`.
3. Every raw `<img>` has both `width` and `height`.
4. No async component still does `if (!x) return null;`.
5. The product list renders skeletons (not a text-only loader) while loading.

## Constraints

- Do **not** rename any class, id, or `data-testid`.
- Do **not** remove existing functionality (fetching, pagination, theming still work).
- Placeholders must reserve the same space the final content occupies so no shift occurs.
