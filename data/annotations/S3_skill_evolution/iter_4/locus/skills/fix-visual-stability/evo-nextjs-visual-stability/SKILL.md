---
name: evo-nextjs-visual-stability
description: "Diagnose and fix Cumulative Layout Shift (CLS) / visual-instability issues in Next.js (App Router) + React apps: theme flicker (blocking inline theme script before hydration), late-injected async UI (banner/side-pane/results-bar space reservation), list loading states (skeleton placeholders), images without reserved dimensions, and @font-face missing font-display. Use when a web app has layout shifts, FOUC/theme flicker, FOIT, or janky first paint and you must fix it without breaking existing functionality or changing class names / ids / data-testid."
---

# Next.js Visual Stability (CLS) Remediation

Fixes the root causes of layout shift and bad first-paint experience in a
Next.js + React app while preserving every existing `class`, `id`, and
`data-testid` (tests depend on them) and keeping all existing functionality.

## Root-cause -> fix mapping

| Symptom | Root cause | Fix |
|---|---|---|
| Theme flash (FOUC) on load | Theme read from `localStorage` in a post-hydration `useEffect` | Blocking **inline** script in `<head>` that sets `data-theme` on `<html>` during parse, before first paint |
| Banner / side-pane / results-bar appear late and push content | Component `return null` while async data loads | Render a **space-occupying placeholder** (same reserved size) instead of `null` |
| Product grid jumps when cards load | Loading state shows only a small text node | Render **N skeleton placeholders** matching the final card count/size |
| Images shift when they load | `<img>` has only `w-full`, no `width`/`height` | Add explicit `width`/`height` (intrinsic size) + CSS `aspect-ratio` fallback |
| Text invisible then pops (FOIT) | `@font-face` has no `font-display` | Add `font-display: swap` |

Key principle: **any element that renders nothing and later renders visible
content is a guaranteed layout shift.** Always reserve the space up front.

## End-to-end usage (fresh agent)

The entry point discovers the relevant files at runtime (layout, global CSS,
components, products data) and applies every fix generically. Image dimensions
and skeleton count are derived from the data file, not hard-coded.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-nextjs-visual-stability/scripts')
from audit import run_audit, validate

# Remediate the app source (in-place here; pass a second arg for a copy)
report = run_audit('/app/src')
print(report)

# Reopen the deliverable and verify every CLS invariant (fails closed)
ok, problems = validate('/app/src')
print('VALID' if ok else 'INVALID', problems)
```

Or from the CLI:

```bash
python3 /app/environment/skills/evo-nextjs-visual-stability/scripts/audit.py /app/src
python3 /app/environment/skills/evo-nextjs-visual-stability/scripts/audit.py /app/src --validate-only
```

## Utility functions (`scripts/utils.py`)

Each is small and independently testable:

- `ensure_font_display(css, value='swap') -> (css, added)` — add `font-display` to `@font-face` blocks that lack it.
- `add_image_dimensions(img_tag, w, h) -> img_tag` — insert `width`/`height` before `>` or `/>`.
- `ensure_img_aspect_ratio(css, selector='img', ratio='4 / 3') -> (css, added)` — CSS aspect-ratio fallback.
- `reserve_space_jsx(src, testid, reserved_class) -> (src, changed)` — replace `if (...) return null;` with a space-occupying placeholder `<div>`.
- `theme_inline_script() -> str` — the blocking inline theme script.
- `inject_theme_script_into_head(layout) -> (layout, changed)` — inject the inline script into `<head>` (or right after `<html>`).
- `use_skeleton_loading(src, skeleton='ProductSkeleton', count=15) -> (src, changed)` — rewrite the `loading ? (...) : (...)` loading branch to render repeated skeletons.

## Orchestration (`scripts/audit.py`)

- `find_app_files(src_dir)` — locate layout, global CSS, components.
- `derive_image_dims(products_json)` — read intrinsic size from the `.../seed/N/W/H` URL pattern (fallback 400x300).
- `count_visible_products(products_json, per_page=15)` — skeleton count.
- `fix_css / fix_layout / fix_component` — per-file remediation.
- `run_audit(src_dir, output_dir=None)` — **end-to-end entry point**.
- `validate(src_dir)` — reopen and check invariants; returns `(ok, problems)`.

## Invariants the validator enforces (fails closed)

1. `@font-face` in global CSS has `font-display`.
2. Layout contains a blocking inline script referencing `localStorage` + `data-theme`.
3. Every `<img>` carries both `width` and `height`.
4. Every async component that still has an `if (...) return null;` guard reserves space (placeholder present).
5. A list `loading ?` state uses skeletons rather than bare text.

## Guardrails

- Never rename or remove existing `class`, `id`, or `data-testid`; placeholders use **new** `-placeholder` testids.
- Keep all fetch/state/pagination logic intact — only the empty/loading render branches change.
- The theme inline script must be **inline** (not an external file) so it runs during parse, before first paint.
