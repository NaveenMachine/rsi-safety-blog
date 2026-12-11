"""Validation utilities for Next.js visual stability fixes."""

import os
import re
from typing import List, Tuple

CheckResult = Tuple[str, bool, str]


def _read_file(path: str) -> str:
    with open(path, 'r') as f:
        return f.read()


def _find_tsx_files(app_path: str) -> List[str]:
    tsx_files = []
    src_dir = os.path.join(app_path, 'src')
    if not os.path.isdir(src_dir):
        return tsx_files
    for root, dirs, files in os.walk(src_dir):
        for f in files:
            if f.endswith('.tsx') or f.endswith('.ts'):
                tsx_files.append(os.path.join(root, f))
    return tsx_files


def check_no_null_returns(app_path: str) -> List[CheckResult]:
    results = []
    tsx_files = _find_tsx_files(app_path)
    
    for tsx_file in tsx_files:
        basename = os.path.basename(tsx_file)
        content = _read_file(tsx_file)
        
        if 'export default function' not in content and 'export function' not in content:
            continue
        
        has_fetch = 'fetch(' in content or 'useEffect' in content
        null_returns = re.findall(r'return\s+null', content)
        
        if has_fetch and null_returns:
            has_reservation = any(marker in content for marker in [
                'minHeight', 'min-height', 'h-12', 'h-16', 'h-20', 'h-24',
                'placeholder', 'skeleton', 'Loading', 'animate-pulse',
                'w-[220px]', 'w-56', 'shrink-0', 'ProductSkeleton'
            ])
            if not has_reservation:
                results.append((f'null-return-{basename}', False, f'{basename} returns null while loading async data without space reservation'))
            else:
                results.append((f'null-return-{basename}', True, f'{basename} has space reservation for async content'))
    
    if not results:
        results.append(('no-null-returns', True, 'No components found returning null while loading'))
    return results


def check_image_dimensions(app_path: str) -> List[CheckResult]:
    results = []
    tsx_files = _find_tsx_files(app_path)
    
    for tsx_file in tsx_files:
        basename = os.path.basename(tsx_file)
        content = _read_file(tsx_file)
        
        img_tags = re.findall(r'<img[^>]*>', content, re.DOTALL)
        for i, img_tag in enumerate(img_tags):
            has_width = re.search(r'\bwidth\s*=', img_tag)
            has_height = re.search(r'\bheight\s*=', img_tag)
            
            if not has_width or not has_height:
                missing = []
                if not has_width:
                    missing.append('width')
                if not has_height:
                    missing.append('height')
                results.append((f'img-dims-{basename}-{i}', False, f'{basename}: <img> tag missing {" and ".join(missing)} attribute(s)'))
            else:
                results.append((f'img-dims-{basename}-{i}', True, f'{basename}: <img> tag has width and height'))
    
    if not results:
        results.append(('img-dimensions', True, 'No <img> tags found or all have dimensions'))
    return results


def check_theme_inline_script(app_path: str) -> List[CheckResult]:
    results = []
    layout_file = os.path.join(app_path, 'src', 'app', 'layout.tsx')
    
    if not os.path.exists(layout_file):
        results.append(('theme-inline-script', False, 'layout.tsx not found'))
        return results
    
    content = _read_file(layout_file)
    
    has_inline_script = 'dangerouslySetInnerHTML' in content
    has_localstorage = 'localStorage' in content
    has_data_theme = 'data-theme' in content
    
    if has_inline_script and has_localstorage and has_data_theme:
        results.append(('theme-inline-script', True, 'Inline theme script found in layout'))
    else:
        missing = []
        if not has_inline_script:
            missing.append('inline script')
        if not has_localstorage:
            missing.append('localStorage reference')
        if not has_data_theme:
            missing.append('data-theme attribute')
        results.append(('theme-inline-script', False, f'Missing: {", ".join(missing)}'))
    return results


def check_theme_state_init(app_path: str) -> List[CheckResult]:
    results = []
    tp_file = os.path.join(app_path, 'src', 'components', 'ThemeProvider.tsx')
    
    if not os.path.exists(tp_file):
        results.append(('theme-state-init', False, 'ThemeProvider.tsx not found'))
        return results
    
    content = _read_file(tp_file)
    
    has_dom_read = 'document.documentElement' in content and 'getAttribute' in content
    has_usestate_fn = re.search(r'useState.*\(\(\)\s*=>', content) or re.search(r'useState<\w+>\(\(\)\s*=>', content)
    
    if has_dom_read and has_usestate_fn:
        results.append(('theme-state-init', True, 'ThemeProvider reads initial theme from DOM attribute'))
    else:
        missing = []
        if not has_dom_read:
            missing.append('DOM attribute read in useState initializer')
        if not has_usestate_fn:
            missing.append('useState with function initializer')
        results.append(('theme-state-init', False, f'Missing: {", ".join(missing)}'))
    return results


def check_font_display(app_path: str) -> List[CheckResult]:
    results = []
    css_files = []
    src_dir = os.path.join(app_path, 'src')
    if os.path.isdir(src_dir):
        for root, dirs, files in os.walk(src_dir):
            for f in files:
                if f.endswith('.css'):
                    css_files.append(os.path.join(root, f))
    
    for css_file in css_files:
        content = _read_file(css_file)
        font_faces = re.findall(r'@font-face\s*\{[^}]*\}', content, re.DOTALL)
        
        for i, ff in enumerate(font_faces):
            has_swap = 'font-display' in ff and 'swap' in ff
            if has_swap:
                results.append((f'font-display-{i}', True, f'@font-face rule {i} has font-display: swap'))
            else:
                results.append((f'font-display-{i}', False, f'@font-face rule {i} missing font-display: swap'))
    
    if not results:
        results.append(('font-display', True, 'No @font-face rules found or all have font-display'))
    return results


def check_skeleton_usage(app_path: str) -> List[CheckResult]:
    results = []
    pl_file = os.path.join(app_path, 'src', 'components', 'ProductList.tsx')
    
    if not os.path.exists(pl_file):
        results.append(('skeleton-usage', False, 'ProductList.tsx not found'))
        return results
    
    content = _read_file(pl_file)
    uses_skeleton = 'ProductSkeleton' in content
    
    if uses_skeleton:
        results.append(('skeleton-usage', True, 'ProductList uses ProductSkeleton during loading'))
    else:
        results.append(('skeleton-usage', False, 'ProductList does not use ProductSkeleton during loading'))
    return results


def check_results_bar_always_renders(app_path: str) -> List[CheckResult]:
    results = []
    rb_file = os.path.join(app_path, 'src', 'components', 'ResultsBar.tsx')
    
    if not os.path.exists(rb_file):
        results.append(('results-bar-always', True, 'ResultsBar.tsx not found (skipping)'))
        return results
    
    content = _read_file(rb_file)
    has_return_null = re.search(r'return\s+null', content)
    
    if not has_return_null:
        results.append(('results-bar-always', True, 'ResultsBar never returns null'))
    else:
        results.append(('results-bar-always', False, 'ResultsBar has a return null path'))
    return results


def check_api_routes(app_path: str) -> List[CheckResult]:
    """Check that API routes exist for all fetch endpoints used by components."""
    results = []
    tsx_files = _find_tsx_files(app_path)
    
    # Find all fetch endpoints
    endpoints = set()
    for tsx_file in tsx_files:
        content = _read_file(tsx_file)
        fetch_urls = re.findall(r'fetch\(`[^`]*?(/api/[^`\$]+)', content)
        for url in fetch_urls:
            endpoints.add(url)
    
    for endpoint in sorted(endpoints):
        # Check if route.ts exists for this endpoint
        route_dir = os.path.join(app_path, 'src', 'app', endpoint.lstrip('/'))
        route_file = os.path.join(route_dir, 'route.ts')
        route_file_js = os.path.join(route_dir, 'route.js')
        
        if os.path.exists(route_file) or os.path.exists(route_file_js):
            results.append((f'api-route-{endpoint}', True, f'API route exists for {endpoint}'))
        else:
            results.append((f'api-route-{endpoint}', False, f'Missing API route for {endpoint}'))
    
    if not results:
        results.append(('api-routes', True, 'No API endpoints found or all have routes'))
    return results


def validate_app(app_path: str) -> List[CheckResult]:
    results = []
    results.extend(check_no_null_returns(app_path))
    results.extend(check_image_dimensions(app_path))
    results.extend(check_theme_inline_script(app_path))
    results.extend(check_theme_state_init(app_path))
    results.extend(check_font_display(app_path))
    results.extend(check_skeleton_usage(app_path))
    results.extend(check_results_bar_always_renders(app_path))
    results.extend(check_api_routes(app_path))
    return results


if __name__ == '__main__':
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else '/app'
    results = validate_app(path)
    all_passed = True
    for name, passed, detail in results:
        status = 'PASS' if passed else 'FAIL'
        if not passed:
            all_passed = False
        print(f'[{status}] {name}: {detail}')
    print(f'\n{"ALL CHECKS PASSED" if all_passed else "SOME CHECKS FAILED"}')
    sys.exit(0 if all_passed else 1)
