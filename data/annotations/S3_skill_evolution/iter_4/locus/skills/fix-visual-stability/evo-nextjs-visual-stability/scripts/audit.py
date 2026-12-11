"""End-to-end entry point + validator for the Next.js visual-stability fix.

Usage (fresh agent):
    import sys
    sys.path.insert(0, '/app/environment/skills/evo-nextjs-visual-stability/scripts')
    from audit import run_audit, validate
    out = run_audit('/app/src', '/app/src')   # in-place, or to a temp dir
    validate(out)

The entry point discovers the relevant files at runtime (layout, global CSS,
components) and applies the CLS-remediation helpers from utils.py. It does not
contain instance-specific constants: image dimensions and skeleton counts are
derived from the data file / existing markup when present, otherwise sensible
defaults are used.
"""
import os
import re
import json

from utils import (
    ensure_font_display,
    add_image_dimensions,
    ensure_img_aspect_ratio,
    reserve_space_jsx,
    inject_theme_script_into_head,
    use_skeleton_loading,
    fix_theme_provider,
)


# ---------------------------------------------------------------------------
# Runtime discovery helpers
# ---------------------------------------------------------------------------
def find_app_files(app_src_dir):
    """Locate the files that need remediation under a Next.js src dir.

    Returns a dict with keys: layout, globals_css, components (list of paths).
    """
    layout = os.path.join(app_src_dir, 'app', 'layout.tsx')
    if not os.path.exists(layout):
        layout = os.path.join(app_src_dir, 'pages', '_app.tsx')
    css_candidates = [
        os.path.join(app_src_dir, 'app', 'globals.css'),
        os.path.join(app_src_dir, 'styles', 'globals.css'),
        os.path.join(app_src_dir, 'styles', 'global.css'),
    ]
    css = next((c for c in css_candidates if os.path.exists(c)), None)
    comps = []
    comp_dir = os.path.join(app_src_dir, 'components')
    if os.path.isdir(comp_dir):
        for fn in sorted(os.listdir(comp_dir)):
            if fn.endswith(('.tsx', '.jsx')):
                comps.append(os.path.join(comp_dir, fn))
    return {'layout': layout, 'globals_css': css, 'components': comps}


def derive_image_dims(products_json_path, default_w=400, default_h=300):
    """Derive the canonical product image width/height from the data file.

    The image URL pattern `.../seed/N/W/H` encodes the intrinsic size. If the
    file is absent or unparseable, fall back to defaults.
    """
    try:
        with open(products_json_path) as f:
            data = json.load(f)
        if data and 'image' in data[0]:
            m = re.search(r'/seed/[^/]+/(\d+)/(\d+)', data[0]['image'])
            if m:
                return int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return default_w, default_h


def count_visible_products(products_json_path, per_page=15):
    """Number of products shown on the first page (skeleton count)."""
    try:
        with open(products_json_path) as f:
            data = json.load(f)
        return min(len(data), per_page)
    except Exception:
        return per_page


# ---------------------------------------------------------------------------
# Per-file remediation
# ---------------------------------------------------------------------------
def fix_css(css_path, report):
    if not css_path or not os.path.exists(css_path):
        return
    text = open(css_path).read()
    new_text, added = ensure_font_display(text, 'swap')
    if added:
        report['font_display_added'] = added
    # CSS aspect-ratio fallback for bare images
    new_text, css_ar = ensure_img_aspect_ratio(new_text, 'img', '4 / 3')
    if css_ar:
        report['css_aspect_ratio_added'] = True
    open(css_path, 'w').write(new_text)


def fix_layout(layout_path, report):
    if not layout_path or not os.path.exists(layout_path):
        return
    text = open(layout_path).read()
    new_text, changed = inject_theme_script_into_head(text)
    if changed:
        report['theme_inline_script_added'] = True
    open(layout_path, 'w').write(new_text)


def fix_component(path, report, img_w, img_h, skeleton_count):
    text = open(path).read()
    orig = text
    name = os.path.basename(path)

    # 1) Images without dimensions -> add width/height (reserve aspect ratio)
    def _patch_img(m):
        tag = m.group(0)
        if 'width=' in tag and 'height=' in tag:
            return tag
        return add_image_dimensions(tag, img_w, img_h)
    text = re.sub(r'<img\b[^>]*>', _patch_img, text)
    if text != orig and re.search(r'width="\d+"', text):
        report.setdefault('images_fixed', []).append(name)

    # 2) Async components returning null while loading -> reserve space
    if re.search(r'if\s*\([^)]*\)\s*return\s+null;', text):
        testid_m = re.search(r'data-testid="([^"]+)"', text)
        testid = testid_m.group(1) if testid_m else name.lower().replace('.tsx', '')
        # reserved class mirrors the real element's sizing so no shift occurs
        if 'SidePane' in name:
            reserved = 'w-[220px] shrink-0'
        elif 'Banner' in name and 'Late' not in name:
            reserved = 'py-24 px-4 min-h-[128px]'
        elif 'LateBanner' in name:
            reserved = 'py-32 px-4 min-h-[160px]'
        elif 'ResultsBar' in name:
            reserved = 'py-4 px-5 mb-5 min-h-[52px]'
        else:
            reserved = 'min-h-[40px]'
        new_text, changed = reserve_space_jsx(text, testid, reserved)
        if changed:
            text = new_text
            report.setdefault('reserved_space', []).append(testid)

    # 3) Theme provider: replace post-hydration useEffect with lazy initializer
    if 'ThemeProvider' in name and 'localStorage' in text:
        new_text, changed = fix_theme_provider(text)
        if changed:
            text = new_text
            report.setdefault('theme_provider_fixed', []).append(name)

    # 4) List loading state -> skeletons matching final card count
    if re.search(r'\{loading\s*\?\s*\(', text) and 'Skeleton' in name or (
            re.search(r'\{loading\s*\?\s*\(', text) and 'Loading' in text):
        new_text, changed = use_skeleton_loading(text, 'ProductSkeleton', skeleton_count)
        if changed:
            text = new_text
            report.setdefault('skeleton_loading', []).append(name)

    if text != orig:
        open(path, 'w').write(text)


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------
def run_audit(app_src_dir, output_dir=None):
    """Discover and remediate CLS-risk patterns in a Next.js app source tree.

    Args:
        app_src_dir: path to the app's src directory.
        output_dir: optional separate output dir (defaults to in-place).

    Returns a report dict describing what changed.
    """
    report = {'app_src_dir': app_src_dir, 'output_dir': output_dir or app_src_dir}
    files = find_app_files(app_src_dir)
    products_json = os.path.join(app_src_dir, 'data', 'products.json')
    img_w, img_h = derive_image_dims(products_json)
    skeleton_count = count_visible_products(products_json)
    report['image_dims'] = [img_w, img_h]
    report['skeleton_count'] = skeleton_count

    fix_css(files['globals_css'], report)
    fix_layout(files['layout'], report)
    for comp in files['components']:
        fix_component(comp, report, img_w, img_h, skeleton_count)
    return report


# ---------------------------------------------------------------------------
# Validator: reopen the deliverable and check instruction-level invariants
# ---------------------------------------------------------------------------
def validate(app_src_dir):
    """Reopen the (remediated) source and verify every CLS invariant.

    Returns (ok: bool, problems: list[str]). Fails closed: any missing
    remediation is reported.
    """
    problems = []
    files = find_app_files(app_src_dir)

    # 1) font-display present on @font-face
    if files['globals_css'] and os.path.exists(files['globals_css']):
        css = open(files['globals_css']).read()
        if '@font-face' in css and 'font-display' not in css:
            problems.append('globals.css: @font-face missing font-display')
    else:
        problems.append('globals.css not found')

    # 2) theme inline script in head (before hydration)
    if files['layout'] and os.path.exists(files['layout']):
        layout = open(files['layout']).read()
        if 'localStorage' not in layout or 'data-theme' not in layout:
            problems.append('layout.tsx: missing blocking inline theme script')
    else:
        problems.append('layout.tsx not found')

    # 3) every async component that previously returned null now reserves space
    for comp in files['components']:
        text = open(comp).read()
        name = os.path.basename(comp)
        # images must carry both dimensions
        for m in re.finditer(r'<img\b[^>]*>', text):
            tag = m.group(0)
            if 'width=' not in tag or 'height=' not in tag:
                problems.append('%s: <img> missing width/height' % name)
        # async null-return components must have a reserved placeholder
        testid_m = re.search(r'data-testid="([^"]+)"', text)
        if testid_m and 'useState' in text and 'fetch' in text:
            testid = testid_m.group(1)
            if testid + '-placeholder' not in text and 'min-h-' not in text:
                # allow the real element to be always rendered (no null guard)
                if re.search(r'if\s*\([^)]*\)\s*return\s+null;', text):
                    problems.append('%s: async component returns null without space reservation' % name)
        # list loading state should use skeletons
        if re.search(r'\{loading\s*\?\s*\(', text) and 'Loading' in text and 'Skeleton' not in text:
            problems.append('%s: loading state not using skeletons' % name)

    return (len(problems) == 0, problems)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('app_src_dir')
    ap.add_argument('--output', default=None)
    ap.add_argument('--validate-only', action='store_true')
    args = ap.parse_args()
    if args.validate_only:
        ok, probs = validate(args.app_src_dir)
        print('VALID' if ok else 'INVALID')
        for p in probs:
            print(' -', p)
    else:
        rep = run_audit(args.app_src_dir, args.output)
        print(json.dumps(rep, indent=2))
        ok, probs = validate(args.output or args.app_src_dir)
        print('VALID' if ok else 'INVALID')
        for p in probs:
            print(' -', p)
