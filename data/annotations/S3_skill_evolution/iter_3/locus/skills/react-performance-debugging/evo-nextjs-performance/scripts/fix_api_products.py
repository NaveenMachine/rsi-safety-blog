"""Fix api/products/route.ts: parallel fetches + fire-and-forget analytics"""

def fix_products_route(src: str) -> str:
    """Transform sequential awaits to parallel, make analytics fire-and-forget."""
    old_pattern = """  const user = await fetchUserFromService();
  const products = await fetchProductsFromService();

  await logAnalyticsToService({ userId: user.id, action: 'view_products', count: products.length });"""
    new_pattern = """  const [user, products] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
  ]);

  // Fire-and-forget: analytics is non-critical, don't block response
  logAnalyticsToService({ userId: user.id, action: 'view_products', count: products.length }).catch(() => {});"""
    if old_pattern in src:
        src = src.replace(old_pattern, new_pattern)
    else:
        import re
        pattern = r"  const user = await fetchUserFromService\(\);\s*\n  const products = await fetchProductsFromService\(\);\s*\n\s*\n  await logAnalyticsToService\(\{ userId: user\.id, action: 'view_products', count: products\.length \}\);"
        replacement = """  const [user, products] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
  ]);

  // Fire-and-forget: analytics is non-critical, don't block response
  logAnalyticsToService({ userId: user.id, action: 'view_products', count: products.length }).catch(() => {});"""
        src = re.sub(pattern, replacement, src)
    return src
