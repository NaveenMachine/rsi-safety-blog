"""Fix ProductList.tsx: useMemo for derived data, useCallback for handlers, memoized review map"""

def fix_product_list(src: str) -> str:
    """Apply React performance best practices to ProductList."""
    
    # Update imports: add useMemo, useCallback
    old_import = "import { useState } from 'react';"
    new_import = "import { useState, useMemo, useCallback } from 'react';"
    if old_import in src:
        src = src.replace(old_import, new_import)
    
    # Replace the computed filteredProducts with useMemo
    old_filtered = """  const filteredProducts = products
    .filter(p => p.name.toLowerCase().includes(filter.toLowerCase()))
    .filter(p => p.inStock)
    .sort((a, b) => sortBy === 'price' ? a.price - b.price : b.rating - a.rating);"""
    new_filtered = """  const filteredProducts = useMemo(() => {
    return products
      .filter(p => p.name.toLowerCase().includes(filter.toLowerCase()))
      .filter(p => p.inStock)
      .sort((a, b) => sortBy === 'price' ? a.price - b.price : b.rating - a.rating);
  }, [products, filter, sortBy]);"""
    if old_filtered in src:
        src = src.replace(old_filtered, new_filtered)
    
    # Replace handleAddToCart with useCallback
    old_handler = """  const handleAddToCart = (productId: string) => {
    setCart(prev => [...prev, productId]);
  };"""
    new_handler = """  const handleAddToCart = useCallback((productId: string) => {
    setCart(prev => [...prev, productId]);
  }, []);"""
    if old_handler in src:
        src = src.replace(old_handler, new_handler)
    
    # Replace getReviewCount with useMemo-based lookup map
    old_review = """  const getReviewCount = (productId: string) => {
    return reviews.filter(r => r.productId === productId).length;
  };"""
    new_review = """  const reviewCountMap = useMemo(() => {
    const map = new Map<string, number>();
    for (const review of reviews) {
      map.set(review.productId, (map.get(review.productId) || 0) + 1);
    }
    return map;
  }, [reviews]);

  const getReviewCount = useCallback((productId: string) => {
    return reviewCountMap.get(productId) || 0;
  }, [reviewCountMap]);"""
    if old_review in src:
        src = src.replace(old_review, new_review)
    
    return src
