"""Fix compare/page.tsx: direct lodash imports, dynamic import for AdvancedAnalysis"""
import re

def fix_compare_page(src: str) -> str:
    """Replace barrel imports with direct imports, add dynamic import for AdvancedAnalysis."""
    
    # Replace lodash barrel import with direct imports
    old_lodash = "import { groupBy, sortBy, meanBy, sumBy, maxBy, minBy } from 'lodash';"
    new_lodash = """import sortBy from 'lodash/sortBy';
import meanBy from 'lodash/meanBy';
import sumBy from 'lodash/sumBy';
import maxBy from 'lodash/maxBy';
import minBy from 'lodash/minBy';"""
    if old_lodash in src:
        src = src.replace(old_lodash, new_lodash)
    
    # Remove mathjs import (will be in the separate AdvancedAnalysis file)
    old_mathjs = "import { mean, std, median, quantileSeq, variance } from 'mathjs';"
    if old_mathjs in src:
        src = src.replace(old_mathjs, "")
    
    # Add dynamic import for AdvancedAnalysis
    # Add next/dynamic import
    if "import dynamic from 'next/dynamic'" not in src:
        src = src.replace("import { useState } from 'react';", "import { useState } from 'react';\nimport dynamic from 'next/dynamic';")
    
    # Add the dynamic import after the imports section
    dynamic_import = """
const AdvancedAnalysis = dynamic(() => import('./AdvancedAnalysis'), {
  loading: () => <div className="p-8 text-center text-gray-500">Loading advanced analysis...</div>,
});
"""
    # Insert after the last import or after the PRODUCTS array
    if "const AdvancedAnalysis = dynamic" not in src:
        # Find a good insertion point - after the PRODUCTS array
        products_end = "];"
        first_products_end = src.find(products_end)
        if first_products_end != -1:
            insert_pos = first_products_end + len(products_end)
            src = src[:insert_pos] + dynamic_import + src[insert_pos:]
    
    # Remove the AdvancedAnalysis function definition from this file
    # Find and remove the function
    pattern = r"function AdvancedAnalysis\(\{ products \}: \{ products: Product\[\] \}\) \{.*?\n\}\n"
    src = re.sub(pattern, "", src, flags=re.DOTALL)
    
    return src


def create_advanced_analysis_component(products_interface: str = None) -> str:
    """Create the separate AdvancedAnalysis component file with mathjs imports."""
    return '''"use client";

import { mean, std, median, quantileSeq, variance } from 'mathjs';
import sortBy from 'lodash/sortBy';

interface Product {
  id: string;
  name: string;
  price: number;
  category: string;
  rating: number;
  reviews: number;
  inStock: boolean;
}

export default function AdvancedAnalysis({ products }: { products: Product[] }) {
  // Using mathjs for statistical calculations
  const prices = products.map(p => p.price);
  const ratings = products.map(p => p.rating);
  const reviews = products.map(p => p.reviews);

  const priceStats = {
    mean: mean(prices),
    median: median(prices),
    std: std(prices),
    variance: variance(prices),
    q1: quantileSeq(prices, 0.25),
    q3: quantileSeq(prices, 0.75),
  };

  const ratingStats = {
    mean: mean(ratings),
    median: median(ratings),
    std: std(ratings),
  };

  const reviewStats = {
    mean: mean(reviews),
    median: median(reviews),
    std: std(reviews),
  };

  // Calculate value score: rating / price * 100
  const valueScores = products.map(p => ({
    name: p.name,
    score: (p.rating / p.price) * 100,
  }));
  const sortedByValue = sortBy(valueScores, 'score').reverse();

  return (
    <div data-testid="advanced-content" className="bg-white rounded-xl shadow-md p-6">
      <h2 className="text-xl font-bold mb-4">Advanced Statistical Analysis</h2>

      <div className="grid grid-cols-3 gap-6">
        <div>
          <h3 className="font-semibold mb-3 text-gray-700">Price Distribution</h3>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Mean:</span><span className="font-mono">${Number(priceStats.mean).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Median:</span><span className="font-mono">${Number(priceStats.median).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Std Dev:</span><span className="font-mono">${Number(priceStats.std).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Variance:</span><span className="font-mono">{Number(priceStats.variance).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Q1 (25%):</span><span className="font-mono">${Number(priceStats.q1).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Q3 (75%):</span><span className="font-mono">${Number(priceStats.q3).toFixed(2)}</span></div>
          </div>
        </div>

        <div>
          <h3 className="font-semibold mb-3 text-gray-700">Rating Analysis</h3>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Mean:</span><span className="font-mono">{Number(ratingStats.mean).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Median:</span><span className="font-mono">{Number(ratingStats.median).toFixed(2)}</span></div>
            <div className="flex justify-between"><span>Std Dev:</span><span className="font-mono">{Number(ratingStats.std).toFixed(3)}</span></div>
          </div>
        </div>

        <div>
          <h3 className="font-semibold mb-3 text-gray-700">Review Volume</h3>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Mean:</span><span className="font-mono">{Number(reviewStats.mean).toFixed(0)}</span></div>
            <div className="flex justify-between"><span>Median:</span><span className="font-mono">{Number(reviewStats.median).toFixed(0)}</span></div>
            <div className="flex justify-between"><span>Std Dev:</span><span className="font-mono">{Number(reviewStats.std).toFixed(0)}</span></div>
          </div>
        </div>
      </div>

      <div className="mt-6">
        <h3 className="font-semibold mb-3 text-gray-700">Value Score Ranking (Rating/Price × 100)</h3>
        <div className="space-y-2">
          {sortedByValue.map((item, i) => (
            <div key={item.name} className="flex items-center gap-3">
              <span className="w-6 h-6 rounded-full bg-blue-600 text-white text-sm flex items-center justify-center">
                {i + 1}
              </span>
              <span className="flex-1">{item.name}</span>
              <span className="font-mono text-blue-600">{item.score.toFixed(3)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
'''
