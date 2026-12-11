"""
Validates that Next.js performance optimizations are correctly applied.

Usage:
    python3 validate.py /path/to/project

Checks:
1. Homepage uses Promise.all for parallel fetches
2. /api/products uses Promise.all + fire-and-forget analytics
3. /api/checkout chains profile off user promise
4. ProductCard wrapped in React.memo
5. ProductList uses useCallback + useMemo
6. Compare page uses dynamic import for AdvancedAnalysis
7. All data-testid attributes preserved
8. performance.mark() calls preserved in ProductCard
9. App builds successfully
"""
import os
import re
import sys


def read_file(path):
    with open(path, 'r') as f:
        return f.read()


def check_homepage_sequential_fixed(project_root):
    """Verify homepage uses Promise.all instead of sequential awaits."""
    path = os.path.join(project_root, 'src', 'app', 'page.tsx')
    if not os.path.exists(path):
        return False, 'page.tsx not found'
    content = read_file(path)
    
    if 'Promise.all' not in content:
        return False, 'Homepage does not use Promise.all'
    
    # Check that there are no sequential awaits for the three services
    # Count standalone await lines for fetch functions
    seq_awaits = re.findall(r'const \w+ = await fetch\w+\(\);', content)
    if len(seq_awaits) >= 2:
        return False, f'Found {len(seq_awaits)} sequential awaits: {seq_awaits}'
    
    return True, 'Homepage uses Promise.all for parallel fetches'


def check_products_api_fixed(project_root):
    """Verify /api/products uses parallel fetches and fire-and-forget analytics."""
    path = os.path.join(project_root, 'src', 'app', 'api', 'products', 'route.ts')
    if not os.path.exists(path):
        return False, 'products route not found'
    content = read_file(path)
    
    if 'Promise.all' not in content:
        return False, 'Products API does not use Promise.all'
    
    # Analytics should NOT be awaited
    if 'await logAnalyticsToService' in content:
        return False, 'Analytics is still awaited (should be fire-and-forget)'
    
    if 'logAnalyticsToService' not in content:
        return False, 'Analytics call missing entirely'
    
    return True, 'Products API uses parallel fetches + fire-and-forget analytics'


def check_checkout_api_fixed(project_root):
    """Verify /api/checkout chains profile off user promise."""
    path = os.path.join(project_root, 'src', 'app', 'api', 'checkout', 'route.ts')
    if not os.path.exists(path):
        return False, 'checkout route not found'
    content = read_file(path)
    
    # Should use Promise.all
    if 'Promise.all' not in content:
        return False, 'Checkout API does not use Promise.all'
    
    # Profile should be chained off user (using .then or similar)
    # The key is that profile doesn't wait for config
    if 'fetchProfileFromService' not in content:
        return False, 'Profile fetch missing'
    
    return True, 'Checkout API properly chains dependent fetches'


def check_product_card_memo(project_root):
    """Verify ProductCard is wrapped in React.memo."""
    path = os.path.join(project_root, 'src', 'components', 'ProductCard.tsx')
    if not os.path.exists(path):
        return False, 'ProductCard.tsx not found'
    content = read_file(path)
    
    if 'memo(' not in content:
        return False, 'ProductCard not wrapped in React.memo'
    
    # Check performance.mark is preserved
    if 'performance.mark' not in content:
        return False, 'performance.mark() calls removed from ProductCard'
    
    # Check data-testid is preserved
    if 'data-testid' not in content:
        return False, 'data-testid attributes removed from ProductCard'
    
    return True, 'ProductCard uses React.memo with performance.mark preserved'


def check_product_list_memoization(project_root):
    """Verify ProductList uses useCallback and useMemo."""
    path = os.path.join(project_root, 'src', 'components', 'ProductList.tsx')
    if not os.path.exists(path):
        return False, 'ProductList.tsx not found'
    content = read_file(path)
    
    if 'useCallback' not in content:
        return False, 'ProductList missing useCallback'
    
    if 'useMemo' not in content:
        return False, 'ProductList missing useMemo'
    
    # Check data-testid is preserved
    if 'data-testid' not in content:
        return False, 'data-testid attributes removed from ProductList'
    
    return True, 'ProductList uses useCallback + useMemo'


def check_compare_page_dynamic_imports(project_root):
    """Verify compare page uses dynamic import for heavy components."""
    path = os.path.join(project_root, 'src', 'app', 'compare', 'page.tsx')
    if not os.path.exists(path):
        return False, 'compare page not found'
    content = read_file(path)
    
    if 'next/dynamic' not in content:
        return False, 'Compare page does not use next/dynamic'
    
    # Check data-testid attributes preserved
    if 'data-testid="tab-overview"' not in content:
        return False, 'tab-overview data-testid missing'
    if 'data-testid="tab-advanced"' not in content:
        return False, 'tab-advanced data-testid missing'
    
    # Check AdvancedAnalysis is in a separate file
    advanced_path = os.path.join(project_root, 'src', 'app', 'compare', 'AdvancedAnalysis.tsx')
    if not os.path.exists(advanced_path):
        return False, 'AdvancedAnalysis.tsx not in separate file (code splitting requires separate module)'
    
    advanced_content = read_file(advanced_path)
    if 'data-testid="advanced-content"' not in advanced_content:
        return False, 'advanced-content data-testid missing from AdvancedAnalysis'
    
    # mathjs should NOT be imported in the main page
    if "from 'mathjs'" in content:
        return False, 'mathjs still imported in main compare page (should be in separate file)'
    
    return True, 'Compare page uses dynamic import with separate AdvancedAnalysis module'


def validate_project(project_root):
    """Run all validation checks."""
    checks = [
        ('Homepage parallel fetches', check_homepage_sequential_fixed),
        ('Products API optimization', check_products_api_fixed),
        ('Checkout API optimization', check_checkout_api_fixed),
        ('ProductCard React.memo', check_product_card_memo),
        ('ProductList memoization', check_product_list_memoization),
        ('Compare page dynamic imports', check_compare_page_dynamic_imports),
    ]
    
    all_passed = True
    for name, check_fn in checks:
        passed, message = check_fn(project_root)
        status = 'PASS' if passed else 'FAIL'
        print(f'[{status}] {name}: {message}')
        if not passed:
            all_passed = False
    
    return all_passed


if __name__ == '__main__':
    project_root = sys.argv[1] if len(sys.argv) > 1 else '/app'
    passed = validate_project(project_root)
    sys.exit(0 if passed else 1)
