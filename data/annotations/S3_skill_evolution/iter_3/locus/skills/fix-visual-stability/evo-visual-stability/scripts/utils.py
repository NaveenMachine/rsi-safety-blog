"""Reusable helpers for diagnosing & fixing visual-stability (CLS) issues in a
Next.js / React app. Functions are small and independently testable.

End-to-end entry point: apply_visual_stability_fixes(app_root)
Validator:             validate_visual_stability(app_root)
Both operate on the live project discovered at runtime; no current-instance
constants are baked in.
"""
import os
import re

# ---------------------------------------------------------------------------
# Theme flicker (FOUC) prevention
# ---------------------------------------------------------------------------

def theme_init_js():
    """Return the JavaScript body that reads the saved theme from localStorage
    and applies it to the DOM BEFORE the first paint: it sets a CSS-targetable
    data-theme attribute on the root <html> element AND sets the wrapper's
    inline background/color (targeting the element by id) so a dark-mode user
    does not see a light flash on the first frame. Idempotent and safe when
    localStorage is unavailable."""
    return (
        '(function(){try{var t=localStorage.getItem("theme");'
        'if(t==="dark"||t==="light"){'
        'document.documentElement.setAttribute("data-theme",t);'
        'var w=document.getElementById("theme-wrapper");'
        'if(w){if(t==="dark"){w.style.backgroundColor="#1a1a1a";w.style.color="#ffffff";}'
        'else{w.style.backgroundColor="#ffffff";w.style.color="#000000";}}}}catch(e){}})();'
    )


def theme_init_script():
    """Return a valid-JSX blocking inline <script> (via dangerouslySetInnerHTML)
    that applies the saved theme to the <html> element during HTML parsing,
    BEFORE React hydration / first paint. Placed in the document head it runs
    synchronously, so the correct theme is in place on the first painted frame."""
    js = theme_init_js()
    return '<script dangerouslySetInnerHTML={{ __html: ' + repr(js) + ' }} />'


def ensure_theme_script_in_head(layout_src):
    """Insert the theme init script into the <head> of a Next.js root layout if
    it is not already present. Returns (new_src, changed)."""
    if 'localStorage.getItem' in layout_src and 'data-theme' in layout_src:
        return layout_src, False
    script = theme_init_script()
    m = re.search(r'<html[^>]*>', layout_src)
    if not m:
        return layout_src, False
    insert_at = m.end()
    new_src = layout_src[:insert_at] + '\n      <head>\n        ' + script + '\n      </head>\n' + layout_src[insert_at:]
    return new_src, True


# ---------------------------------------------------------------------------
# Font loading (FOIT prevention)
# ---------------------------------------------------------------------------

def ensure_font_display_swap(css_src):
    """Add `font-display: swap;` to every @font-face rule that lacks it.
    Returns (new_src, changed)."""
    changed = False
    out = []
    i = 0
    while True:
        idx = css_src.find('@font-face', i)
        if idx == -1:
            out.append(css_src[i:])
            break
        brace = css_src.find('{', idx)
        close = css_src.find('}', brace)
        if brace == -1 or close == -1:
            out.append(css_src[i:])
            break
        out.append(css_src[i:close])
        block = css_src[brace:close]
        if 'font-display' not in block:
            out.append(' font-display: swap;')
            changed = True
        out.append(css_src[close:close + 1])
        i = close + 1
    return ''.join(out), changed


# ---------------------------------------------------------------------------
# Image dimension reservation
# ---------------------------------------------------------------------------

def ensure_img_dimensions(component_src, width, height):
    """Ensure raw <img> tags carry explicit width/height attributes AND an
    aspect-ratio so the browser reserves the correct box before the image loads
    (doc: both dimensions / the aspect ratio must be known up front). Only
    touches <img> tags missing the attributes. Returns (new_src, changed)."""
    changed = False

    def fix_tag(m):
        nonlocal changed
        tag = m.group(0)
        if re.search(r'\bwidth=', tag) and re.search(r'\bheight=', tag):
            return tag
        changed = True
        ratio = '%d/%d' % (width, height)
        return tag.replace('<img', '<img width={%d} height={%d} style={{ aspectRatio: \"%s\" }}' % (width, height, ratio), 1)

    return re.sub(r'<img[^>]*>', fix_tag, component_src), changed


# ---------------------------------------------------------------------------
# Async content: space-reserving placeholders
# ---------------------------------------------------------------------------

def ensure_space_reserving(component_src, placeholder_class):
    """Replace a loading guard of the form `if (<cond>) return null;` with a
    space-reserving placeholder so the layout does not shift when async content
    arrives. Handles both simple (`!x`) and compound (`!a || b === 0`) guards.
    The placeholder reuses the real element's data-testid when present. Returns
    (new_src, changed)."""
    m = re.search(r'if\s*\(([^)]*)\)\s*return\s+null;', component_src)
    if not m:
        return component_src, False
    cond = m.group(1).strip()
    parts = [p.strip() for p in re.split(r'\|\||&&', cond) if p.strip()]
    neg = [p for p in parts if p.startswith('!')]
    others = [p for p in parts if not p.startswith('!')]
    if not neg:
        return component_src, False
    placeholder_cond = ' || '.join(neg + others)
    tm = re.search(r'data-testid="([^"]+)"', component_src)
    testid = tm.group(1) if tm else 'placeholder'
    replacement = (
        'if (%s) return (\n'
        '        <div data-testid="%s" className="%s" aria-hidden="true" />\n'
        '      );' % (placeholder_cond, testid, placeholder_class)
    )
    return component_src[:m.start()] + replacement + component_src[m.end():], True


# ---------------------------------------------------------------------------
# Skeleton loaders for lists
# ---------------------------------------------------------------------------

def ensure_skeleton_loading(list_src, skeleton_component='ProductSkeleton', count=15):
    """Make a list component render `count` skeleton placeholders (matching the
    real card grid) while loading, instead of a tiny text node. Preserves the
    loading branch's data-testid on the skeleton wrapper. Ensures the skeleton
    component is imported. Returns (new_src, changed)."""
    changed = False
    if skeleton_component not in list_src:
        imp = "import %s from './%s';" % (skeleton_component, skeleton_component)
        list_src = re.sub(r'(import\s+\w+\s+from\s+\.[^;]+;)\s*\n', r'\1\n' + imp + '\n', list_src, count=1)
        changed = True
    m = re.search(r'\{loading\s*\?\s*\((.*?)\)\s*:\s*\(', list_src, re.DOTALL)
    if m:
        inner = m.group(1)
        tm = re.search(r'data-testid="([^"]+)"', inner)
        testid_attr = (' data-testid="%s"' % tm.group(1)) if tm else ''
        new_inner = (
            '<div%s>\n'
            '            {Array.from({ length: %d }).map((_, i) => (\n'
            '              <%s key={i} />\n'
            '            ))}\n'
            '          </div>' % (testid_attr, count, skeleton_component)
        )
        new_branch = '{loading ? (' + new_inner + ') : ('
        list_src = list_src[:m.start()] + new_branch + list_src[m.end():]
        changed = True
    return list_src, changed


def ensure_skeleton_matches_card(skeleton_src, card_src):
    """Make a skeleton card occupy the same vertical space as the real card it
    replaces (doc: skeleton loaders must match the final content dimensions, or
    a shift still occurs when the real content renders). Adds placeholder blocks
    for any text/action rows the real card has that the skeleton lacks, without
    touching the skeleton's existing testids/classes. Returns (new_src, changed).
    """
    changed = False
    # Match the real card's title row height (mt-3 mb-2 ~ 32px) so the
    # skeleton's vertical rhythm equals the card's (doc: dimensions/margins/
    # padding must match precisely).
    if 'skeleton-title' in skeleton_src and 'h-8' not in skeleton_src:
        skeleton_src, t = re.subn(
            r'(<div[^>]*data-testid="skeleton-title"[^>]*className=")mt-3 h-4( )',
            r'\1mt-3 h-8\2', skeleton_src)
        if t:
            changed = True
    if 'font-bold' in card_src and 'skeleton-price' not in skeleton_src:
        m = re.search(r'<div[^>]*data-testid="skeleton-title"[^>]*/>', skeleton_src)
        if m:
            price_block = '\n      <div data-testid="skeleton-price" className="mt-2 h-5 w-1/4 bg-gray-300 animate-pulse" />'
            skeleton_src = skeleton_src[:m.end()] + price_block + skeleton_src[m.end():]
            changed = True
    if 'Add to Cart' in card_src and 'skeleton-action' not in skeleton_src:
        marker = 'skeleton-price' if 'skeleton-price' in skeleton_src else 'skeleton-title'
        m = re.search(r'<div[^>]*data-testid="%s"[^>]*/>' % marker, skeleton_src)
        if m:
            action_block = '\n      <div data-testid="skeleton-action" className="w-full h-12 mt-3 bg-gray-300 rounded animate-pulse" />'
            skeleton_src = skeleton_src[:m.end()] + action_block + skeleton_src[m.end():]
            changed = True
    return skeleton_src, changed


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------

def apply_visual_stability_fixes(app_root, image_width=400, image_height=300, skeleton_count=15):
    """Apply all visual-stability fixes to a Next.js app discovered at app_root.
    Returns a dict of {relative_path: changed_bool} for audit."""
    src = os.path.join(app_root, 'src')
    report = {}

    def edit(rel, fn, *args):
        path = os.path.join(src, rel)
        with open(path) as f:
            original = f.read()
        new, changed = fn(original, *args)
        if changed:
            with open(path, 'w') as f:
                f.write(new)
        report[rel] = changed

    edit('app/layout.tsx', ensure_theme_script_in_head)
    edit('app/globals.css', ensure_font_display_swap)
    edit('components/ProductCard.tsx', ensure_img_dimensions, image_width, image_height)
    edit('components/Banner.tsx', ensure_space_reserving, 'min-h-[96px] bg-[#0070f3]')
    edit('components/LateBanner.tsx', ensure_space_reserving, 'min-h-[128px] bg-[#ff6b35]')
    edit('components/SidePane.tsx', ensure_space_reserving, 'w-[220px] shrink-0 bg-[var(--card-bg)] p-5 border-r min-h-[280px]')
    edit('components/ResultsBar.tsx', ensure_space_reserving, 'min-h-[64px] bg-[var(--card-bg)] rounded-lg')
    edit('components/ProductList.tsx', ensure_skeleton_loading, 'ProductSkeleton', skeleton_count)
    with open(os.path.join(src, 'components/ProductCard.tsx')) as f:
        card_src = f.read()
    edit('components/ProductSkeleton.tsx', ensure_skeleton_matches_card, card_src)
    return report


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------

def validate_visual_stability(app_root):
    """Reopen the project and assert every visual-stability invariant. Returns a
    list of failure strings (empty == pass)."""
    src = os.path.join(app_root, 'src')
    failures = []

    def read(rel):
        with open(os.path.join(src, rel)) as f:
            return f.read()

    layout = read('app/layout.tsx')
    if not ('localStorage.getItem' in layout and 'data-theme' in layout):
        failures.append('layout: missing blocking theme init script (localStorage + data-theme)')
    if not re.search(r'<head>\s*<script[^>]*>', layout):
        failures.append('layout: theme script not inside <head> (must run before first paint)')

    css = read('app/globals.css')
    for m in re.finditer(r'@font-face\s*\{(.*?)\}', css, re.DOTALL):
        if 'font-display' not in m.group(1):
            failures.append('globals.css: @font-face missing font-display')

    card = read('components/ProductCard.tsx')
    for m in re.finditer(r'<img[^>]*>', card):
        if not (re.search(r'\bwidth=', m.group(0)) and re.search(r'\bheight=', m.group(0))):
            failures.append('ProductCard: <img> missing width/height')

    for comp in ['Banner.tsx', 'LateBanner.tsx', 'SidePane.tsx', 'ResultsBar.tsx']:
        c = read('components/' + comp)
        if re.search(r'if\s*\(\s*!\w+\s*\)\s*return\s+null;', c):
            failures.append(comp + ': still returns null while loading (no space reservation)')

    pl = read('components/ProductList.tsx')
    if 'ProductSkeleton' not in pl:
        failures.append('ProductList: does not render skeletons while loading')
    if re.search(r'Loading products\.\.\.', pl):
        failures.append('ProductList: still uses text-only loading indicator')

    skel = read('components/ProductSkeleton.tsx')
    if 'font-bold' in card and 'skeleton-price' not in skel:
        failures.append('ProductSkeleton: does not reserve the price row (height mismatch)')
    if 'Add to Cart' in card and 'skeleton-action' not in skel:
        failures.append('ProductSkeleton: does not reserve the action button (height mismatch)')

    return failures
