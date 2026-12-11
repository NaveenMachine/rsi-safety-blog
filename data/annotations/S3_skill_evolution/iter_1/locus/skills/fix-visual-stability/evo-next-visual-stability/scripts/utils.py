"""Reusable helpers for diagnosing and validating visual-stability (CLS) fixes
in Next.js/React apps. Each function is small and independently testable.

The functions operate on raw file text (no Next.js runtime required) so they
can be used as a static audit before/after editing, plus a Playwright-based
runtime CLS probe for end-to-end verification.
"""

import re
from pathlib import Path


def read_text(path):
    return Path(path).read_text(encoding="utf-8")


def _script_applies_theme(body):
    """True if a script body reads localStorage and applies theme to DOM."""
    if 'localStorage' not in body:
        return False
    return ('data-theme' in body or 'classList' in body or
            '.style' in body or 'setAttribute' in body)


def check_prehydration_theme_script(layout_text):
    """The theme must be applied by a blocking inline script during HTML parse
    (inside <head>), BEFORE React hydration. The script must read localStorage
    and apply the theme to the DOM (data attribute, class, or inline style).
    Returns (ok, reasons).

    Recognizes:
      * a literal inline <script>...</script> block, and
      * a JSX <script dangerouslySetInnerHTML={{__html: X}} /> where X is a
        string (possibly defined in a const above) containing the code.
    The script must not have a src/async/defer attribute so it runs during
    parse, before first paint."""
    reasons = []
    ok = False

    # Find all <script ...> tags without src/async/defer.
    script_tags = re.findall(
        r'<script(?![^>]*\bsrc=)(?![^>]*\basync)(?![^>]*\bdefer)[^>]*>',
        layout_text, flags=re.IGNORECASE)

    for tag in script_tags:
        # Form 1: literal inline content between <script> and </script>
        end = layout_text.find('</script>', layout_text.find(tag))
        if end != -1:
            start = layout_text.find('>', layout_text.find(tag)) + 1
            body = layout_text[start:end]
            if _script_applies_theme(body):
                ok = True
                break
        # Form 2: dangerouslySetInnerHTML with a referenced identifier
        if 'dangerouslySetInnerHTML' in tag:
            idm = re.search(r'__html:\s*(\w+)', tag)
            if idm:
                var = idm.group(1)
                # find its definition as a template or quoted string
                defm = re.search(
                    re.escape(var) + r'\s*=\s*`((?:[^`]|\\`)*)`',
                    layout_text, flags=re.DOTALL)
                if not defm:
                    defm = re.search(
                        re.escape(var) + r"\s*=\s*'((?:[^'\\]|\\.)*)'",
                        layout_text, flags=re.DOTALL)
                if defm and _script_applies_theme(defm.group(1)):
                    ok = True
                    break

    if not ok:
        reasons.append('no blocking inline script in layout head/body that reads '
                       'localStorage and applies theme to DOM before hydration')

    # The script must be in <head> so it runs during parse, before first paint.
    if ok:
        head_match = re.search(r'<head>(.*?)</head>', layout_text,
                               flags=re.DOTALL | re.IGNORECASE)
        if head_match and '<script' not in head_match.group(1).lower():
            reasons.append('theme script should live in <head> so it runs during parse')
            ok = False
    return ok, reasons


def check_font_display_swap(css_text):
    """Every @font-face rule should declare font-display: swap to avoid FOIT.
    Returns (ok, reasons)."""
    rules = re.findall(r'@font-face\s*\{(.*?)\}', css_text, flags=re.DOTALL)
    if not rules:
        return True, []
    reasons = []
    for i, rule in enumerate(rules):
        if not re.search(r'font-display\s*:\s*swap', rule):
            reasons.append(f'@font-face rule #{i + 1} lacks font-display: swap (FOIT risk)')
    return (len(reasons) == 0), reasons


def check_img_dimensions(tsx_text):
    """Raw <img> tags must carry explicit width+height attributes (or CSS
    aspect-ratio + one dimension) so the browser can reserve space. Returns
    (ok, reasons)."""
    reasons = []
    for m in re.finditer(r'<img\b(.*?)/?>', tsx_text, flags=re.DOTALL):
        tag = m.group(0)
        has_w = re.search(r'\bwidth\s*[={]', tag) or 'aspect-ratio' in tag
        has_h = re.search(r'\bheight\s*[={]', tag) or 'aspect-ratio' in tag
        if not (has_w and has_h):
            reasons.append(f'img tag without explicit width+height/aspect-ratio: {tag[:80]}...')
    return (len(reasons) == 0), reasons


def check_no_null_loading_returns(tsx_text, testid):
    """A component that owns an async UI region must NOT return null while
    loading (that injects content later and shifts layout). It should render a
    space-reserving placeholder instead. Returns (ok, reasons).

    Only the pure loading-guard form `if (!x) return null;` is flagged. A
    compound guard like `if (!visible || total === 0) return null` is a
    legitimate data-driven hide and is not a loading-time layout shift."""
    reasons = []
    for m in re.finditer(r'if\s*\(\s*!(\w+)\s*\)\s*return\s+null;', tsx_text):
        if '||' in m.group(0):
            continue
        reasons.append(f'component returns null while loading (guard: {m.group(1)}) -> '
                       f'layout shift; render a space-reserving placeholder instead')
    return (len(reasons) == 0), reasons


def check_skeleton_used(tsx_text, skeleton_component='ProductSkeleton'):
    """The product list should render same-sized skeletons while loading rather
    than a small text node. Returns (ok, reasons).

    The loading branch (true side of a `loading ? A : B` ternary) must render
    the skeleton component, directly or via a variable that maps to it."""
    reasons = []
    if skeleton_component not in tsx_text:
        reasons.append(f'{skeleton_component} is available but not referenced in the list')
        return (len(reasons) == 0), reasons

    # Find the true branch of the loading ternary.
    m = re.search(r'loading\s*\?\s*(.+?)\s*:\s*', tsx_text, flags=re.DOTALL)
    branch = m.group(1) if m else ''

    renders_skeleton = skeleton_component in branch
    if not renders_skeleton:
        # The branch may reference a variable (e.g. `skeletons`) that is
        # defined as an array of the skeleton component.
        idm = re.search(r'\b(\w+)\b', branch.strip())
        if idm:
            var = idm.group(1)
            defline = re.search(
                r'const\s+' + re.escape(var) + r'\s*=.*' + re.escape(skeleton_component),
                tsx_text, flags=re.DOTALL)
            if defline:
                renders_skeleton = True

    if not renders_skeleton:
        reasons.append('loading branch does not render full-size skeletons')
        if re.search(r'[Ll]oading', branch):
            reasons.append('list still shows a small text loader while loading')
    return (len(reasons) == 0), reasons


# ---------------------------------------------------------------------------
# Aggregated static audit
# ---------------------------------------------------------------------------

APP_DIRS = {
    'layout': 'src/app/layout.tsx',
    'globals': 'src/app/globals.css',
    'page': 'src/app/page.tsx',
    'theme': 'src/components/ThemeProvider.tsx',
    'banner': 'src/components/Banner.tsx',
    'late_banner': 'src/components/LateBanner.tsx',
    'results_bar': 'src/components/ResultsBar.tsx',
    'side_pane': 'src/components/SidePane.tsx',
    'product_card': 'src/components/ProductCard.tsx',
    'product_list': 'src/components/ProductList.tsx',
}


def audit_app(app_root):
    """Run all static checks over the app. Returns dict of check -> (ok, reasons)."""
    root = Path(app_root)
    results = {}

    layout = read_text(root / APP_DIRS['layout'])
    results['prehydration_theme_script'] = check_prehydration_theme_script(layout)

    css = read_text(root / APP_DIRS['globals'])
    results['font_display_swap'] = check_font_display_swap(css)

    card = read_text(root / APP_DIRS['product_card'])
    results['img_dimensions'] = check_img_dimensions(card)

    for key, fname in [('banner', 'banner'), ('late_banner', 'late_banner'),
                       ('results_bar', 'results_bar'), ('side_pane', 'side_pane')]:
        text = read_text(root / APP_DIRS[fname])
        results[f'no_null_loading_{key}'] = check_no_null_loading_returns(text, fname)

    plist = read_text(root / APP_DIRS['product_list'])
    results['skeleton_used'] = check_skeleton_used(plist)

    return results


def print_audit(results):
    all_ok = True
    for name, (ok, reasons) in sorted(results.items()):
        status = 'PASS' if ok else 'FAIL'
        if not ok:
            all_ok = False
        print(f'[{status}] {name}')
        for r in reasons:
            print(f'        - {r}')
    return all_ok
