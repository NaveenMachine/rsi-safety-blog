import json
import os
import re
from typing import List, Tuple, Dict, Any


def build_inline_theme_script() -> str:
    return (
        "try{var t=localStorage.getItem('theme');"
        "if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}}catch(e){}"
    )


def inject_inline_theme_script(layout_src: str) -> Tuple[str, bool]:
    if 'localStorage.getItem' in layout_src and 'data-theme' in layout_src:
        return layout_src, False
    script_tag = (
        "<script dangerouslySetInnerHTML={{ __html: "
        + json.dumps(build_inline_theme_script())
        + " }} />"
    )
    html_open = re.search(r'(<html[^>]*>)', layout_src)
    if html_open:
        pos = html_open.end()
        new_src = layout_src[:pos] + '\n      ' + script_tag + '\n      ' + layout_src[pos:]
        return new_src, True
    body_open = re.search(r'(<body[^>]*>)', layout_src)
    if body_open:
        pos = body_open.start()
        new_src = layout_src[:pos] + script_tag + '\n      ' + layout_src[pos:]
        return new_src, True
    return layout_src, False


def add_font_display_swap(css_src: str) -> Tuple[str, bool]:
    def fix_font_face(match):
        block = match.group(0)
        if 'font-display' in block:
            return block
        idx = block.rfind('}')
        return block[:idx].rstrip() + '\n  font-display: swap;\n}'
    pattern = r'@font-face\s*\{[^}]*\}'
    new_css, count = re.subn(pattern, fix_font_face, css_src)
    return new_css, count > 0


def parse_image_dimensions_from_url(url: str) -> Tuple[int, int, bool]:
    m = re.search(r'/([0-9]+)/([0-9]+)$', url)
    if m:
        return int(m.group(1)), int(m.group(2)), True
    return 0, 0, False


def add_image_dimensions(product_card_src: str, products_json_path: str) -> Tuple[str, bool]:
    with open(products_json_path, 'r') as f:
        products = json.load(f)
    dims = set()
    for p in products:
        w, h, ok = parse_image_dimensions_from_url(p.get('image', ''))
        if ok:
            dims.add((w, h))
    if not dims:
        return product_card_src, False
    w, h = sorted(dims)[0]
    if 'width=' in product_card_src and 'height=' in product_card_src:
        return product_card_src, False
    img_pattern = r'(<img\s[^>]*?src=\{[^}]*\})'
    def add_dims(match):
        return match.group(1) + '\n        width={' + str(w) + '}\n        height={' + str(h) + '}'
    new_src, count = re.subn(img_pattern, add_dims, product_card_src)
    return new_src, count > 0


def _make_placeholder(testid: str, min_height: int) -> str:
    return (
        "React.createElement('div', { 'data-testid': '" + testid + "', "
        "style: { minHeight: " + str(min_height) + ", visibility: 'hidden' } })"
    )


def ensure_space_reservation(component_src: str, testid: str, min_height: int) -> Tuple[str, bool]:
    if 'visibility' in component_src and 'hidden' in component_src:
        return component_src, False
    null_return = re.search(
        r'if\s*\(\s*!(\w+)\s*\)\s*return\s+null\s*;', component_src)
    if not null_return:
        return component_src, False
    var_name = null_return.group(1)
    ph = _make_placeholder(testid, min_height)
    placeholder = 'if (!' + var_name + ') return ' + ph + ';'
    new_src = component_src[:null_return.start()] + placeholder + component_src[null_return.end():]
    return new_src, True


def ensure_skeleton_match(product_list_src: str, per_page: int = 15) -> Tuple[str, bool]:
    if 'loading-text' not in product_list_src:
        return product_list_src, False
    old_loading = re.search(
        r'<div\s+data-testid="loading-text"[^>]*>.*?</div>|<div\s+data-testid="loading-text"[^>]*/>',
        product_list_src)
    if not old_loading:
        return product_list_src, False
    skeleton_block = (
        'Array.from({ length: ' + str(per_page) + ' }).map((_, i) => (\n'
        '            <ProductSkeleton key={i} />\n'
        '          ))'
    )
    new_src = (product_list_src[:old_loading.start()]
               + skeleton_block
               + product_list_src[old_loading.end():])
    return new_src, True


def ensure_resultsbar_reservation(results_bar_src: str) -> Tuple[str, bool]:
    if 'visibility' in results_bar_src and 'hidden' in results_bar_src:
        return results_bar_src, False
    null_return = re.search(
        r'if\s*\(\s*!visible\s*\|\|\s*totalProducts\s*===\s*0\s*\)\s*return\s+null\s*;',
        results_bar_src)
    if not null_return:
        return results_bar_src, False
    ph = _make_placeholder('results-bar', 52)
    placeholder = 'if (!visible || totalProducts === 0) return ' + ph + ';'
    new_src = (results_bar_src[:null_return.start()]
               + placeholder
               + results_bar_src[null_return.end():])
    return new_src, True


def _ensure_react_import(src: str) -> str:
    """Ensure React is imported if React.createElement is used."""
    if 'React.createElement' in src and 'import React' not in src:
        # Add import React from 'react' after the first import line
        first_import = re.search(r"^import .*$", src, re.MULTILINE)
        if first_import:
            pos = first_import.end()
            return src[:pos] + "
import React from 'react';" + src[pos:]
        # No imports, add at top
        return "import React from 'react';
" + src
    return src


def _apply(path: str, transform, label: str, results: Dict[str, Any], *args):
    if os.path.exists(path):
        with open(path, 'r') as f:
            src = f.read()
        new_src, modified = transform(src, *args)
        if modified:
            new_src = _ensure_react_import(new_src)
            with open(path, 'w') as f:
                f.write(new_src)
            results['modified'].append((os.path.basename(path), label))
        else:
            results['skipped'].append((os.path.basename(path), label + ' already present'))
    else:
        results['skipped'].append((os.path.basename(path), 'not found'))


def run_fixes(project_root: str) -> Dict[str, Any]:
    results = {'modified': [], 'skipped': []}
    src = os.path.join(project_root, 'src')
    _apply(os.path.join(src, 'app/layout.tsx'), inject_inline_theme_script,
           'inline theme script', results)
    _apply(os.path.join(src, 'app/globals.css'), add_font_display_swap,
           'font-display: swap', results)
    _apply(os.path.join(src, 'components/ProductCard.tsx'), add_image_dimensions,
           'image width/height', results,
           os.path.join(src, 'data/products.json'))
    _apply(os.path.join(src, 'components/Banner.tsx'), ensure_space_reservation,
           'space reservation', results, 'promo-banner', 120)
    _apply(os.path.join(src, 'components/LateBanner.tsx'), ensure_space_reservation,
           'space reservation', results, 'late-banner', 160)
    _apply(os.path.join(src, 'components/SidePane.tsx'), ensure_space_reservation,
           'space reservation', results, 'side-pane', 400)
    _apply(os.path.join(src, 'components/ResultsBar.tsx'), ensure_resultsbar_reservation,
           'space reservation', results)
    _apply(os.path.join(src, 'components/ProductList.tsx'), ensure_skeleton_match,
           'skeleton match', results)
    return results


def _read(project_root, rel):
    p = os.path.join(project_root, rel)
    if not os.path.exists(p):
        return None
    with open(p, 'r') as f:
        return f.read()


def validate(project_root: str) -> Dict[str, Any]:
    issues = []
    src = 'src/'
    layout = _read(project_root, src + 'app/layout.tsx')
    if layout is None:
        issues.append('layout.tsx not found')
    elif 'localStorage.getItem' not in layout or 'data-theme' not in layout:
        issues.append('layout.tsx: missing inline theme script')
    elif 'dangerouslySetInnerHTML' not in layout:
        issues.append('layout.tsx: no dangerouslySetInnerHTML')
    css = _read(project_root, src + 'app/globals.css')
    if css is None:
        issues.append('globals.css not found')
    elif 'font-display' not in css or 'swap' not in css:
        issues.append('globals.css: missing font-display: swap')
    card = _read(project_root, src + 'components/ProductCard.tsx')
    if card is None:
        issues.append('ProductCard.tsx not found')
    elif 'width=' not in card or 'height=' not in card:
        issues.append('ProductCard.tsx: img missing width/height')
    for name, rel in [('Banner.tsx', 'components/Banner.tsx'),
                      ('LateBanner.tsx', 'components/LateBanner.tsx'),
                      ('SidePane.tsx', 'components/SidePane.tsx'),
                      ('ResultsBar.tsx', 'components/ResultsBar.tsx')]:
        c = _read(project_root, src + rel)
        if c is None:
            issues.append(name + ' not found')
        elif 'visibility' not in c or 'hidden' not in c:
            issues.append(name + ': no space reservation')
    plist = _read(project_root, src + 'components/ProductList.tsx')
    if plist is None:
        issues.append('ProductList.tsx not found')
    elif '<ProductSkeleton' not in plist:
        issues.append('ProductList.tsx: no ProductSkeleton')
    return {'passed': len(issues) == 0, 'issues': issues}
