"""
Applies Next.js performance optimizations to a project.

Usage:
    python3 apply_fixes.py /path/to/project
"""
import os
import re
import sys


def write_file(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)


def fix_homepage_sequential_fetches(project_root):
    path = os.path.join(project_root, 'src', 'app', 'page.tsx')
    if not os.path.exists(path):
        return False
    with open(path, 'r') as f:
        content = f.read()
    if 'Promise.all' in content:
        return False
    fixed = """// src/app/page.tsx
import { fetchUserFromService, fetchProductsFromService, fetchReviewsFromService } from '@/services/api-client';
import { ProductList } from '@/components/ProductList';

export const dynamic = 'force-dynamic';

export default async function HomePage() {
  const [user, products, reviews] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
    fetchReviewsFromService(),
  ]);

  return (
    <main className="min-h-screen bg-gray-50 p-8">
      <header className="mb-8">
        <div className="flex justify-between items-start">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Welcome, {user.name}!</h1>
            <p className="text-gray-600">Browse our {products.length} products</p>
          </div>
          <a
            href="/compare"
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
          >
            Compare Products
          </a>
        </div>
      </header>
      <ProductList products={products} reviews={reviews} />
    </main>
  );
}
"""
    write_file(path, fixed)
    return True


def fix_products_api_route(project_root):
    path = os.path.join(project_root, 'src', 'app', 'api', 'products', 'route.ts')
    if not os.path.exists(path):
        return False
    with open(path, 'r') as f:
        content = f.read()
    if 'Promise.all' in content:
        return False
    fixed = """// src/app/api/products/route.ts
import { NextRequest, NextResponse } from 'next/server';
import {
  fetchUserFromService,
  fetchProductsFromService,
  logAnalyticsToService,
} from '@/services/api-client';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
  const [user, products] = await Promise.all([
    fetchUserFromService(),
    fetchProductsFromService(),
  ]);

  logAnalyticsToService({ userId: user.id, action: 'view_products', count: products.length }).catch(() => {});

  return NextResponse.json({ products });
}
"""
    write_file(path, fixed)
    return True


def fix_checkout_api_route(project_root):
    path = os.path.join(project_root, 'src', 'app', 'api', 'checkout', 'route.ts')
    if not os.path.exists(path):
        return False
    with open(path, 'r') as f:
        content = f.read()
    fixed = """// src/app/api/checkout/route.ts
import { NextRequest, NextResponse } from 'next/server';
import {
  fetchUserFromService,
  fetchConfigFromService,
  fetchProfileFromService,
} from '@/services/api-client';

export const dynamic = 'force-dynamic';

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => ({}));

  const userPromise = fetchUserFromService();
  const configPromise = fetchConfigFromService();
  const profilePromise = userPromise.then(user => fetchProfileFromService(user.id));

  const [user, config, profile] = await Promise.all([userPromise, configPromise, profilePromise]);

  return NextResponse.json({
    success: true,
    user: { id: user.id, name: user.name },
    profile,
    config: { currency: config.currency },
  });
}
"""
    write_file(path, fixed)
    return True


def fix_product_card_memo(project_root):
    """Wrap ProductCard in React.memo to prevent unnecessary re-renders."""
    path = os.path.join(project_root, 'src', 'components', 'ProductCard.tsx')
    if not os.path.exists(path):
        return False
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    if 'memo(' in content:
        return False
    # Add memo import after 'use client'
    content = content.replace(
        "'use client';",
        "'use client';\nimport { memo } from 'react';"
    )
    # Wrap export function in memo()
    content = content.replace(
        'export function ProductCard({ product, reviewCount, onAddToCart, isInCart }: Props) {',
        'export const ProductCard = memo(function ProductCard({ product, reviewCount, onAddToCart, isInCart }: Props) {'
    )
    # Find the component's closing brace (last } in the file)
    # The component is the last function in the file
    lines = content.split('\n')
    # Find the line with the memo wrapper start
    start_idx = None
    for idx, line in enumerate(lines):
        if 'export const ProductCard = memo(function ProductCard' in line:
            start_idx = idx
            break
    if start_idx is not None:
        # Find the last } in the file (component closing brace)
        end_idx = None
        for idx in range(len(lines) - 1, start_idx, -1):
            if lines[idx].strip() == '}':
                end_idx = idx
                break
        if end_idx is not None:
            lines[end_idx] = '});'
            content = '\n'.join(lines)
    write_file(path, content)
    return True


def fix_product_list_memoization(project_root):
    path = os.path.join(project_root, 'src', 'components', 'ProductList.tsx')
    if not os.path.exists(path):
        return False
    with open(path, 'r') as f:
        content = f.read()
    if 'useCallback' in content:
        return False
    content = content.replace(
        "import { useState } from 'react';",
        "import { useState, useCallback, useMemo } from 'react';"
    )
    old_handler = "  const handleAddToCart = (productId: string) => {\n    setCart(prev => [...prev, productId]);\n  };"
    new_handler = "  const handleAddToCart = useCallback((productId: string) => {\n    setCart(prev => [...prev, productId]);\n  }, []);"
    content = content.replace(old_handler, new_handler)
    old_review_count = "  const getReviewCount = (productId: string) => {\n    return reviews.filter(r => r.productId === productId).length;\n  };"
    new_review_count = "  const reviewCountMap = useMemo(() => {\n    const map: Record<string, number> = {};\n    for (const review of reviews) {\n      map[review.productId] = (map[review.productId] || 0) + 1;\n    }\n    return map;\n  }, [reviews]);"
    content = content.replace(old_review_count, new_review_count)
    content = content.replace(
        'reviewCount={getReviewCount(product.id)}',
        'reviewCount={reviewCountMap[product.id] || 0}'
    )
    old_filter = "  const filteredProducts = products\n    .filter(p => p.name.toLowerCase().includes(filter.toLowerCase()))\n    .filter(p => p.inStock)\n    .sort((a, b) => sortBy === 'price' ? a.price - b.price : b.rating - a.rating);"
    new_filter = "  const filteredProducts = useMemo(() =>\n    products\n    .filter(p => p.name.toLowerCase().includes(filter.toLowerCase()))\n    .filter(p => p.inStock)\n    .sort((a, b) => sortBy === 'price' ? a.price - b.price : b.rating - a.rating),\n  [products, filter, sortBy]);"
    content = content.replace(old_filter, new_filter)
    write_file(path, content)
    return True


def fix_compare_page_dynamic_imports(project_root):
    path = os.path.join(project_root, 'src', 'app', 'compare', 'page.tsx')
    if not os.path.exists(path):
        return False
    with open(path, 'r') as f:
        content = f.read()
    if 'next/dynamic' in content:
        return False
    match = re.search(
        r'(function AdvancedAnalysis\(\{ products \}: \{ products: Product\[\] \} \} \).*?\n\})',
        content,
        re.DOTALL
    )
    if not match:
        return False
    advanced_func = match.group(1)
    advanced_path = os.path.join(project_root, 'src', 'app', 'compare', 'AdvancedAnalysis.tsx')
    advanced_content = "'use client';\n\nimport { sortBy } from 'lodash';\nimport { mean, std, median, quantileSeq, variance } from 'mathjs';\n\ninterface Product {\n  id: string;\n  name: string;\n  price: number;\n  category: string;\n  rating: number;\n  reviews: number;\n  inStock: boolean;\n}\n\n" + advanced_func.replace('function AdvancedAnalysis', 'export default function AdvancedAnalysis') + "\n"
    write_file(advanced_path, advanced_content)
    content = content.replace(match.group(1), '')
    content = re.sub(r"import \{ groupBy, sortBy, meanBy, sumBy, maxBy, minBy \} from 'lodash';\n", '', content)
    content = re.sub(r"import \{ mean, std, median, quantileSeq, variance \} from 'mathjs';\n", '', content)
    content = content.replace(
        "import { useState } from 'react';",
        "import { useState } from 'react';\nimport dynamic from 'next/dynamic';\nimport { sortBy, meanBy, sumBy, maxBy, minBy } from 'lodash';"
    )
    dynamic_import = "\nconst AdvancedAnalysis = dynamic(() => import('./AdvancedAnalysis'), {\n  loading: () => <div className=\"bg-white rounded-xl shadow-md p-6 text-center text-gray-500\">Loading analysis...</div>,\n});\n"
    content = re.sub(
        r"(const PRODUCTS: Product\[\] = \[[^\]]*\];)",
        r"\1" + dynamic_import,
        content,
        flags=re.DOTALL
    )
    write_file(path, content)
    return True


def apply_all_fixes(project_root):
    results = {}
    results['homepage_sequential'] = fix_homepage_sequential_fetches(project_root)
    results['products_api'] = fix_products_api_route(project_root)
    results['checkout_api'] = fix_checkout_api_route(project_root)
    results['product_card_memo'] = fix_product_card_memo(project_root)
    results['product_list_memoization'] = fix_product_list_memoization(project_root)
    results['compare_dynamic_imports'] = fix_compare_page_dynamic_imports(project_root)
    return results


if __name__ == '__main__':
    project_root = sys.argv[1] if len(sys.argv) > 1 else '/app'
    results = apply_all_fixes(project_root)
    for name, applied in results.items():
        status = 'APPLIED' if applied else 'SKIPPED'
        print(f'{name}: {status}')
