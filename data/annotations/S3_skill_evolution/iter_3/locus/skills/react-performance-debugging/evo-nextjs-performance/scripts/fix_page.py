"""Fix page.tsx: sequential awaits -> parallel Promise.all"""

def fix_homepage(src: str) -> str:
    """Transform sequential awaits in page.tsx to parallel Promise.all."""
    old_pattern = """  const user = await fetchUserFromService();
  const products = await fetchProductsFromService();
  const reviews = await fetchReviewsFromService();"""
    new_pattern = """  const [user, products, reviews] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
    fetchReviewsFromService(),
  ]);"""
    if old_pattern in src:
        src = src.replace(old_pattern, new_pattern)
    else:
        # Try more flexible matching
        import re
        pattern = r"  const user = await fetchUserFromService\(\);\s*\n  const products = await fetchProductsFromService\(\);\s*\n  const reviews = await fetchReviewsFromService\(\);"
        replacement = """  const [user, products, reviews] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
    fetchReviewsFromService(),
  ]);"""
        src = re.sub(pattern, replacement, src)
    return src
