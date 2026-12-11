"""Main orchestrator: applies all performance fixes to the Next.js e-commerce app."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fix_page import fix_homepage
from fix_api_products import fix_products_route
from fix_product_card import fix_product_card
from fix_product_list import fix_product_list
from fix_compare_page_v2 import fix_compare_page, create_advanced_analysis_component


def read_file(path: str) -> str:
    with open(path, 'r') as f:
        return f.read()


def write_file(path: str, content: str) -> None:
    with open(path, 'w') as f:
        f.write(content)


def apply_all_fixes(app_root: str) -> dict:
    """Apply all performance fixes. Returns dict of files modified."""
    modified = {}
    
    # 1. Fix homepage: parallel fetches
    page_path = os.path.join(app_root, 'src/app/page.tsx')
    src = read_file(page_path)
    fixed = fix_homepage(src)
    if fixed != src:
        write_file(page_path, fixed)
        modified['page.tsx'] = 'parallel Promise.all'
    
    # 2. Fix products API route: parallel + fire-and-forget
    route_path = os.path.join(app_root, 'src/app/api/products/route.ts')
    src = read_file(route_path)
    fixed = fix_products_route(src)
    if fixed != src:
        write_file(route_path, fixed)
        modified['api/products/route.ts'] = 'parallel + fire-and-forget analytics'
    
    # 3. Fix ProductCard: React.memo
    card_path = os.path.join(app_root, 'src/components/ProductCard.tsx')
    src = read_file(card_path)
    fixed = fix_product_card(src)
    if fixed != src:
        write_file(card_path, fixed)
        modified['ProductCard.tsx'] = 'React.memo wrapper'
    
    # 4. Fix ProductList: useMemo, useCallback, review map
    list_path = os.path.join(app_root, 'src/components/ProductList.tsx')
    src = read_file(list_path)
    fixed = fix_product_list(src)
    if fixed != src:
        write_file(list_path, fixed)
        modified['ProductList.tsx'] = 'useMemo + useCallback + review map'
    
    # 5. Fix compare page: direct imports + dynamic import
    compare_path = os.path.join(app_root, 'src/app/compare/page.tsx')
    src = read_file(compare_path)
    fixed = fix_compare_page(src)
    if fixed != src:
        write_file(compare_path, fixed)
        modified['compare/page.tsx'] = 'direct imports + dynamic import'
    
    # 6. Create AdvancedAnalysis as separate component file
    advanced_path = os.path.join(app_root, 'src/app/compare/AdvancedAnalysis.tsx')
    if not os.path.exists(advanced_path):
        content = create_advanced_analysis_component()
        write_file(advanced_path, content)
        modified['compare/AdvancedAnalysis.tsx'] = 'new file (code-split boundary)'
    
    return modified


def validate_fixes(app_root: str) -> list:
    """Validate that all fixes are correctly applied. Returns list of issues."""
    issues = []
    
    # Check page.tsx has Promise.all
    page_src = read_file(os.path.join(app_root, 'src/app/page.tsx'))
    if 'Promise.all' not in page_src:
        issues.append('page.tsx: missing Promise.all')
    if 'await fetchUserFromService()' in page_src:
        issues.append('page.tsx: still has sequential await for user')
    
    # Check products route
    route_src = read_file(os.path.join(app_root, 'src/app/api/products/route.ts'))
    if 'Promise.all' not in route_src:
        issues.append('api/products/route.ts: missing Promise.all')
    if 'await logAnalyticsToService' in route_src:
        issues.append('api/products/route.ts: analytics still awaited')
    
    # Check ProductCard has memo
    card_src = read_file(os.path.join(app_root, 'src/components/ProductCard.tsx'))
    if 'memo(' not in card_src:
        issues.append('ProductCard.tsx: missing React.memo')
    if 'performance.mark' not in card_src:
        issues.append('ProductCard.tsx: missing performance.mark (constraint violation)')
    if 'data-testid' not in card_src:
        issues.append('ProductCard.tsx: missing data-testid (constraint violation)')
    
    # Check ProductList has memoization
    list_src = read_file(os.path.join(app_root, 'src/components/ProductList.tsx'))
    if 'useMemo' not in list_src:
        issues.append('ProductList.tsx: missing useMemo')
    if 'useCallback' not in list_src:
        issues.append('ProductList.tsx: missing useCallback')
    
    # Check compare page
    compare_src = read_file(os.path.join(app_root, 'src/app/compare/page.tsx'))
    if "from 'lodash'" in compare_src and "from 'lodash/" not in compare_src:
        issues.append('compare/page.tsx: still using lodash barrel import')
    if "from 'mathjs'" in compare_src:
        issues.append('compare/page.tsx: still importing mathjs barrel')
    if 'next/dynamic' not in compare_src and 'dynamic(' not in compare_src:
        issues.append('compare/page.tsx: missing dynamic import')
    if 'data-testid="advanced-content"' not in compare_src:
        # Check if it's in the separate file
        advanced_path = os.path.join(app_root, 'src/app/compare/AdvancedAnalysis.tsx')
        if os.path.exists(advanced_path):
            adv_src = read_file(advanced_path)
            if 'data-testid="advanced-content"' not in adv_src:
                issues.append('advanced-content testid missing from both files')
        else:
            issues.append('compare/page.tsx: missing data-testid="advanced-content"')
    
    # Check AdvancedAnalysis is a separate file
    advanced_path = os.path.join(app_root, 'src/app/compare/AdvancedAnalysis.tsx')
    if not os.path.exists(advanced_path):
        issues.append('compare/AdvancedAnalysis.tsx: file not created (code-split boundary missing)')
    
    return issues


def run(app_root: str = '/app') -> dict:
    """End-to-end: apply fixes and validate."""
    modified = apply_all_fixes(app_root)
    issues = validate_fixes(app_root)
    return {'modified': modified, 'issues': issues}


if __name__ == '__main__':
    app_root = sys.argv[1] if len(sys.argv) > 1 else '/app'
    result = run(app_root)
    print("Modified files:")
    for f, desc in result['modified'].items():
        print(f"  {f}: {desc}")
    if result['issues']:
        print("\nValidation issues:")
        for issue in result['issues']:
            print(f"  ✗ {issue}")
        sys.exit(1)
    else:
        print("\n✓ All validations passed")
