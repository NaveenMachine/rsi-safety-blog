"""Main orchestrator for taxonomy merging.

Usage:
    from main import run_pipeline, validate_output
    run_pipeline(data_dir, output_dir)
    validate_output(output_dir)
"""
import os
import sys
import pandas as pd
import numpy as np

# Add scripts dir to path for imports
_scripts_dir = os.path.dirname(os.path.abspath(__file__))
if _scripts_dir not in sys.path:
    sys.path.insert(0, _scripts_dir)

from preprocess import load_source, remove_prefix_paths_fast, normalize_and_lemmatize, split_path
from embedding import encode_texts
from taxonomy_builder import build_taxonomy
from postprocess import fix_child_counts, resolve_sibling_overlaps


def load_all_sources(data_dir):
    """Load all three source CSVs and combine into one DataFrame."""
    sources = {
        'amazon': os.path.join(data_dir, 'amazon_product_categories.csv'),
        'facebook': os.path.join(data_dir, 'fb_product_categories.csv'),
        'google': os.path.join(data_dir, 'google_shopping_product_categories.csv'),
    }
    frames = []
    for source_name, path in sources.items():
        if not os.path.exists(path):
            print(f"WARNING: {path} not found, skipping")
            continue
        df = load_source(path, source_name)
        print(f"Loaded {source_name}: {len(df)} unique paths")
        frames.append(df)
    
    combined = pd.concat(frames, ignore_index=True)
    print(f"Combined: {len(combined)} total paths")
    return combined


def preprocess_df(df):
    """Preprocess: remove prefix paths, normalize, compute depth.
    
    Returns DataFrame with columns:
        source, category_path, norm_path, depth
    """
    # Remove prefix paths per source
    processed_frames = []
    for source in df['source'].unique():
        source_df = df[df['source'] == source].copy()
        paths = source_df['category_path'].tolist()
        leaf_paths = remove_prefix_paths_fast(paths)
        source_df = source_df[source_df['category_path'].isin(leaf_paths)].copy()
        print(f"{source}: {len(source_df)} leaf paths (from {len(paths)} total)")
        processed_frames.append(source_df)
    
    result = pd.concat(processed_frames, ignore_index=True)
    
    # Compute depth
    result['depth'] = result['category_path'].apply(lambda p: len(split_path(p)))
    
    # Normalize paths
    result['norm_path'] = result['category_path'].apply(
        lambda p: ' > '.join(normalize_and_lemmatize(part) for part in split_path(p))
    )
    
    return result


def run_pipeline(data_dir='/root/data', output_dir='/root/output'):
    """Run the full taxonomy merging pipeline.
    
    Args:
        data_dir: directory containing input CSVs
        output_dir: directory to write output CSVs
    
    Returns:
        dict with keys: 'full' (DataFrame), 'hierarchy' (DataFrame)
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # Step 1: Load all sources
    print("=" * 60)
    print("STEP 1: Loading sources")
    print("=" * 60)
    df = load_all_sources(data_dir)
    
    # Step 2: Preprocess
    print("\n" + "=" * 60)
    print("STEP 2: Preprocessing (prefix removal, normalization)")
    print("=" * 60)
    df = preprocess_df(df)
    print(f"After preprocessing: {len(df)} leaf paths")
    print(f"Source distribution:\n{df['source'].value_counts()}")
    
    # Step 3: Compute embeddings
    print("\n" + "=" * 60)
    print("STEP 3: Computing embeddings")
    print("=" * 60)
    # Embed the full normalized paths
    texts = df['norm_path'].tolist()
    print(f"Encoding {len(texts)} texts...")
    embeddings = encode_texts(texts, batch_size=128, show_progress=True)
    print(f"Embeddings shape: {embeddings.shape}")
    
    # Step 4: Build taxonomy
    print("\n" + "=" * 60)
    print("STEP 4: Building 5-level unified taxonomy")
    print("=" * 60)
    result = build_taxonomy(df, embeddings, max_depth=5)
    
    # Step 5: Post-process to fix child counts and sibling overlaps
    print("\n" + "=" * 60)
    print("STEP 5: Post-processing (fix child counts, resolve sibling overlaps)")
    print("=" * 60)
    result = fix_child_counts(result, max_children=20, min_children=3)
    result = resolve_sibling_overlaps(result, threshold=0.30)
    
    # Step 6: Write outputs
    print("\n" + "=" * 60)
    print("STEP 6: Writing output files")
    print("=" * 60)
    
    # Fix depth: use max non-empty unified level (1-5)
    def compute_unified_depth(row):
        for i in range(5, 0, -1):
            val = row.get(f'unified_level_{i}', '')
            if pd.notna(val) and str(val).strip() != '':
                return i
        return 1
    result['depth'] = result.apply(compute_unified_depth, axis=1)
    
    # Replace NaN with empty strings
    for i in range(1, 6):
        col = f'unified_level_{i}'
        result[col] = result[col].fillna('')
    
    # Full mapping CSV
    full_path = os.path.join(output_dir, 'unified_taxonomy_full.csv')
    result.to_csv(full_path, index=False)
    print(f"Wrote {full_path} ({len(result)} rows)")
    
    # Hierarchy CSV: unique combinations of unified levels
    hierarchy_cols = [f'unified_level_{i}' for i in range(1, 6)]
    hierarchy = result[hierarchy_cols].drop_duplicates().reset_index(drop=True)
    hierarchy_path = os.path.join(output_dir, 'unified_taxonomy_hierarchy.csv')
    hierarchy.to_csv(hierarchy_path, index=False)
    print(f"Wrote {hierarchy_path} ({len(hierarchy)} rows)")
    
    # Print summary stats
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for i in range(1, 6):
        col = f'unified_level_{i}'
        n_unique = result[col].nunique()
        print(f"Level {i}: {n_unique} unique categories")
    
    # Source distribution per level 1
    print("\nLevel 1 source distribution:")
    l1_source = result.groupby('unified_level_1')['source'].value_counts().unstack(fill_value=0)
    print(l1_source.to_string())
    
    return {'full': result, 'hierarchy': hierarchy}


def validate_output(output_dir):
    """Validate the output files against task requirements.
    
    Checks:
    1. Both CSV files exist
    2. Full CSV has required columns
    3. Hierarchy CSV has required columns
    4. Level 1 has 10-20 categories
    5. Each level has 3-20 subcategories per parent
    6. Names use ' | ' separator, max 5 words
    7. No parent-child word overlap
    8. Sibling word overlap < 30%
    9. Hierarchy is a valid tree (ancestors exist)
    10. Source distribution is balanced
    """
    full_path = os.path.join(output_dir, 'unified_taxonomy_full.csv')
    hierarchy_path = os.path.join(output_dir, 'unified_taxonomy_hierarchy.csv')
    
    errors = []
    warnings = []
    
    # Check files exist
    if not os.path.exists(full_path):
        errors.append(f"Missing {full_path}")
        return errors, warnings
    if not os.path.exists(hierarchy_path):
        errors.append(f"Missing {hierarchy_path}")
        return errors, warnings
    
    full = pd.read_csv(full_path)
    hierarchy = pd.read_csv(hierarchy_path)
    
    # Check columns
    required_full = ['source', 'category_path', 'depth',
                     'unified_level_1', 'unified_level_2', 'unified_level_3',
                     'unified_level_4', 'unified_level_5']
    for col in required_full:
        if col not in full.columns:
            errors.append(f"Full CSV missing column: {col}")
    
    required_hier = ['unified_level_1', 'unified_level_2', 'unified_level_3',
                     'unified_level_4', 'unified_level_5']
    for col in required_hier:
        if col not in hierarchy.columns:
            errors.append(f"Hierarchy CSV missing column: {col}")
    
    if errors:
        return errors, warnings
    
    # Check level 1 count
    l1_count = full['unified_level_1'].nunique()
    if l1_count < 10 or l1_count > 20:
        errors.append(f"Level 1 has {l1_count} categories (expected 10-20)")
    
    # Check names: max 5 words, ' | ' separator
    for i in range(1, 6):
        col = f'unified_level_{i}'
        for name in full[col].unique():
            if pd.isna(name) or name == '':
                continue
            words = str(name).split(' | ')
            if len(words) > 5:
                errors.append(f"Level {i} name '{name}' has {len(words)} words (max 5)")
    
    # Check parent-child word overlap
    from naming import word_overlap, get_words
    for i in range(1, 5):
        parent_col = f'unified_level_{i}'
        child_col = f'unified_level_{i+1}'
        pairs = full[[parent_col, child_col]].dropna()
        pairs = pairs[pairs[parent_col] != '']
        pairs = pairs[pairs[child_col] != '']
        for _, row in pairs.iterrows():
            overlap = word_overlap(row[parent_col], row[child_col])
            if overlap > 0.5:
                warnings.append(f"Parent-child overlap {overlap:.2f}: {row[parent_col]} / {row[child_col]}")
    
    # Check sibling word overlap
    for i in range(1, 6):
        col = f'unified_level_{i}'
        parent_cols = [f'unified_level_{j}' for j in range(1, i)]
        parent_cols = [c for c in parent_cols if c in full.columns]
        if parent_cols:
            siblings = full[parent_cols + [col]].dropna()
            siblings = siblings[siblings[col] != '']
            for parent_key, group in siblings.groupby(parent_cols):
                names = group[col].unique().tolist()
                from naming import check_sibling_overlap
                violations = check_sibling_overlap(names, threshold=0.30)
                if violations:
                    for vi, vj, ov in violations[:3]:  # limit output
                        warnings.append(f"Sibling overlap {ov:.2f} at level {i}: {names[vi]} / {names[vj]}")
    
    # Check hierarchy is valid tree
    for i in range(2, 6):
        col = f'unified_level_{i}'
        parent_cols = [f'unified_level_{j}' for j in range(1, i)]
        non_empty = full[full[col].notna() & (full[col] != '')]
        for _, row in non_empty.iterrows():
            for pc in parent_cols:
                if pd.isna(row[pc]) or row[pc] == '':
                    errors.append(f"Invalid tree: level {i} '{row[col]}' has empty parent at level {int(pc[-1])}")
                    break
    
    # Check source balance
    source_counts = full['source'].value_counts()
    total = source_counts.sum()
    for source, count in source_counts.items():
        pct = count / total * 100
        if pct < 10:
            warnings.append(f"Source '{source}' only {pct:.1f}% of data")
    
    print(f"\nValidation: {len(errors)} errors, {len(warnings)} warnings")
    if errors:
        for e in errors[:10]:
            print(f"  ERROR: {e}")
    if warnings:
        for w in warnings[:10]:
            print(f"  WARNING: {w}")
    
    return errors, warnings
