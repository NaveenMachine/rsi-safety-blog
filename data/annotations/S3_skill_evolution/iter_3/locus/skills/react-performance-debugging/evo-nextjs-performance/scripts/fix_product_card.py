"""Fix ProductCard.tsx: wrap in React.memo (preserve performance.mark)"""

def fix_product_card(src: str) -> str:
    """Wrap ProductCard in React.memo while preserving performance.mark."""
    # Add memo import
    if "import { memo } from 'react'" not in src and "import { memo, useCallback } from 'react'" not in src:
        src = src.replace("'use client';", "'use client';\n\nimport { memo } from 'react';")
    
    # Wrap the component in memo
    old_export = "export function ProductCard({ product, reviewCount, onAddToCart, isInCart }: Props) {"
    new_export = "function ProductCardComponent({ product, reviewCount, onAddToCart, isInCart }: Props) {"
    if old_export in src:
        src = src.replace(old_export, new_export)
    
    # Add memo wrapper at the end
    if "export const ProductCard = memo(ProductCardComponent)" not in src:
        src = src.rstrip() + "\n\nexport const ProductCard = memo(ProductCardComponent);\n"
    
    return src
