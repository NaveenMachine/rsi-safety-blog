"""
End-to-end taxonomy merging pipeline with constraint post-processing.
"""
import sys
import os
import re
import numpy as np
import pandas as pd
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    normalize_text, normalize_category_name, load_all_sources,
    remove_prefix_paths, compute_embeddings, cluster_by_similarity,
    write_full_mapping, write_hierarchy
)

STOPWORDS = {
    'the', 'a', 'an', 'and', 'or', 'of', 'for', 'in', 'on', 'to',
    'with', 'by', 'at', 'from', 'as', 'is', 'are', 'was', 'were',
    'be', 'been', 'being', 'has', 'have', 'had', 'do', 'does',
    'did', 'will', 'would', 'could', 'should', 'may', 'might',
    'can', 'shall', 'this', 'that', 'these', 'those', 'it',
    'its', 'our', 'your', 'my', 'his', 'her', 'their',
    'all', 'any', 'each', 'every', 'no', 'not', 'only', 'own',
    'same', 'so', 'than', 'too', 'very', 'just', 'also', 'into',
    'over', 'under', 'between', 'through', 'during', 'before',
    'after', 'above', 'below', 'up', 'down', 'out', 'off',
    'again', 'further', 'then', 'once', 'here', 'there', 'when',
    'where', 'why', 'how', 'what', 'which', 'who', 'whom',
    'supply', 'supplies', 'product', 'products', 'item', 'items',
    'part', 'parts', 'accessory', 'accessories', 'equipment',
    'tool', 'tools', 'device', 'devices', 'gear', 'kit', 'kits',
    'set', 'sets', 'pack', 'packs', 'bundle', 'other', 'others',
    'misc', 'miscellaneous', 'general', 'various', 'assorted',
    'store', 'stores', 'shop', 'shops', 'center', 'centers',
    'section', 'sections', 'category', 'categories', 'type', 'types',
    'kind', 'kinds', 'style', 'styles', 'model', 'models',
    'brand', 'brands', 'manufacturer', 'manufacturers',
    'size', 'sizes', 'color', 'colors', 'colour', 'colours',
}


def clean_stopwords(text):
    words = text.split()
    cleaned = [w for w in words if w not in STOPWORDS and len(w) > 1]
    return ' '.join(cleaned)


def get_lemmatizer():
    try:
        import nltk
        from nltk.stem import WordNetLemmatizer
        try:
            nltk.data.find('corpora/wordnet')
        except LookupError:
            nltk.download('wordnet', quiet=True)
            try:
                nltk.data.find('corpora/wordnet')
            except LookupError:
                nltk.download('omw-1.4', quiet=True)
        return WordNetLemmatizer()
    except Exception:
        return None


def normalize_for_naming(text, lemmatizer=None):
    cleaned = normalize_text(text)
    if lemmatizer:
        words = cleaned.split()
        words = [lemmatizer.lemmatize(w) for w in words]
        cleaned = ' '.join(words)
    cleaned = clean_stopwords(cleaned)
    return cleaned.strip()


def name_words(name, lemmatizer=None):
    """Get the normalized word set of a unified category name."""
    if not isinstance(name, str) or not name.strip() or name == 'nan':
        return set()
    return set(normalize_for_naming(name, lemmatizer).split())


def format_name(words, lemmatizer=None):
    """Format a list of words into a ' | '-separated name, max 5 words."""
    seen = set()
    out = []
    for w in words:
        if w and w not in seen and len(w) > 1:
            out.append(w)
            seen.add(w)
        if len(out) >= 5:
            break
    if not out:
        return "General"
    return ' | '.join(w.capitalize() for w in out)


def representative_words(paths, lemmatizer, max_words=3, coverage=0.70):
    """Pick words that appear in >= coverage fraction of member paths.
    
    This ensures the resulting name is representative (70%+) of its subcategories.
    """
    if not paths:
        return []
    n = len(paths)
    # Count how many paths contain each word
    word_path_count = Counter()
    for p in paths:
        pw = set(normalize_for_naming(p, lemmatizer).split())
        for w in pw:
            if w not in STOPWORDS and len(w) > 1:
                word_path_count[w] += 1
    
    # Words covering >= coverage fraction
    good = [(w, c) for w, c in word_path_count.items() if c / n >= coverage]
    good.sort(key=lambda x: -x[1])
    
    selected = []
    seen = set()
    for w, c in good:
        if w not in seen:
            selected.append(w)
            seen.add(w)
        if len(selected) >= max_words:
            break
    
    # If not enough high-coverage words, fall back to most frequent
    if len(selected) < max_words:
        for w, c in word_path_count.most_common():
            if w not in seen and w not in STOPWORDS and len(w) > 1:
                selected.append(w)
                seen.add(w)
            if len(selected) >= max_words:
                break
    return selected[:max_words]


def generate_name_from_cluster(members, member_paths, parent_words=None, max_words=3, lemmatizer=None):
    """Generate a representative name from cluster members using path coverage.
    
    Args:
        members: list of source category names
        member_paths: list of full source category paths for the members
        parent_words: words to avoid (from parent)
        max_words: max words in name
    """
    if parent_words is None:
        parent_words = set()
    
    # Use representative words from member paths (coverage-based)
    words = representative_words(member_paths, lemmatizer, max_words=max_words + 2, coverage=0.70)
    
    # Filter out parent words, keep order
    final = []
    seen = set()
    for w in words:
        if w not in parent_words and w not in seen and w not in STOPWORDS:
            final.append(w)
            seen.add(w)
        if len(final) >= max_words:
            break
    
    if not final:
        # Fallback: most frequent words from member names
        wc = Counter()
        for name in members:
            for w in name_words(name, lemmatizer):
                if w not in parent_words and w not in STOPWORDS:
                    wc[w] += 1
        for w, c in wc.most_common(max_words):
            if w not in seen:
                final.append(w)
                seen.add(w)
    
    if not final:
        return "General"
    return format_name(final, lemmatizer)


def build_context(df, level_col, val, lemmatizer, n_children=5, name_weight=3):
    level_num = int(level_col.split('_')[-1])
    child_col = f'src_level_{level_num + 1}'
    mask = df[level_col] == val
    sub = df[mask]
    normalized_val = normalize_for_naming(val, lemmatizer)
    parts = [normalized_val] * name_weight
    if len(sub) > 0 and child_col in sub.columns:
        child_counts = sub[child_col].value_counts().head(n_children)
        for child_val in child_counts.index:
            if child_val and child_val.strip():
                parts.append(normalize_for_naming(child_val, lemmatizer))
    return ' . '.join(parts)


def jaccard(a, b):
    wa, wb = name_words(a), name_words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def postprocess_sibling_overlap(df, lemmatizer):
    """Rename siblings that have >=30% word overlap with another sibling.
    
    For each parent group, if two children overlap, add a distinguishing token
    from the renamed child's member paths to make it distinct.
    """
    for level in range(2, 6):
        parent_cols = [f'unified_level_{i}' for i in range(1, level)]
        child_col = f'unified_level_{level}'
        
        for parent_key, group in df.groupby(parent_cols):
            children = [c for c in group[child_col].unique() if c and str(c).strip() and str(c) != 'nan']
            if len(children) < 2:
                continue
            
            # Find overlapping pairs
            rename_map = {}  # old_name -> new_name
            child_set = list(children)
            
            for idx, child in enumerate(child_set):
                for other in child_set:
                    if other == child:
                        continue
                    if jaccard(child, other) >= 0.30:
                        # Need to distinguish child from other
                        # Find a distinguishing token in child's paths not in other
                        child_mask = group[child_col] == child
                        child_paths = group.loc[child_mask, 'category_path'].tolist()
                        other_words = name_words(other, lemmatizer) | name_words(child, lemmatizer)
                        
                        # Get candidate distinguishing words from child paths
                        cand = representative_words(child_paths, lemmatizer, max_words=8, coverage=0.40)
                        new_words = list(name_words(child, lemmatizer))
                        for w in cand:
                            if w not in other_words and w not in new_words:
                                new_words.append(w)
                        
                        new_name = format_name(new_words[:5], lemmatizer)
                        # Verify it's now distinct
                        if jaccard(new_name, other) < 0.30:
                            rename_map[child] = new_name
                        break
            
            if rename_map:
                for old, new in rename_map.items():
                    mask = df[child_col] == old
                    df.loc[mask, child_col] = new
    
    return df


def postprocess_parent_child_overlap(df, lemmatizer):
    """Ensure child names don't have >=50% overlap with parent names.
    
    Add a distinguishing token from the child's paths.
    """
    for level in range(2, 6):
        parent_col = f'unified_level_{level-1}'
        child_col = f'unified_level_{level}'
        
        for parent_key, group in df.groupby(parent_col):
            parent = parent_key if isinstance(parent_key, str) else parent_key[0] if isinstance(parent_key, tuple) else parent_key
            children = [c for c in group[child_col].unique() if c and str(c).strip() and str(c) != 'nan']
            parent_words = name_words(parent, lemmatizer)
            
            for child in children:
                if jaccard(parent, child) >= 0.50:
                    child_mask = group[child_col] == child
                    child_paths = group.loc[child_mask, 'category_path'].tolist()
                    cand = representative_words(child_paths, lemmatizer, max_words=8, coverage=0.40)
                    new_words = list(name_words(child, lemmatizer))
                    for w in cand:
                        if w not in parent_words and w not in new_words:
                            new_words.append(w)
                    new_name = format_name(new_words[:5], lemmatizer)
                    if jaccard(parent, new_name) < 0.50:
                        mask = df[child_col] == child
                        df.loc[mask, child_col] = new_name
    
    return df


def postprocess_representativeness(df, lemmatizer):
    """Rename categories where <70% of member paths share a token with the name.
    
    Re-derive the name using coverage-based token selection.
    """
    for level in range(1, 6):
        col = f'unified_level_{level}'
        for cat in df[col].dropna().unique():
            if not str(cat).strip() or str(cat) == 'nan':
                continue
            mask = df[col] == cat
            paths = df.loc[mask, 'category_path'].tolist()
            if not paths:
                continue
            cat_words = name_words(cat, lemmatizer)
            if not cat_words:
                continue
            covered = sum(1 for p in paths if cat_words & name_words(p, lemmatizer))
            frac = covered / len(paths)
            if frac < 0.70:
                # Re-derive name with coverage-based tokens
                new_words = representative_words(paths, lemmatizer, max_words=3, coverage=0.70)
                new_name = format_name(new_words, lemmatizer)
                if new_name != cat:
                    # Verify improved coverage
                    new_cat_words = name_words(new_name, lemmatizer)
                    new_covered = sum(1 for p in paths if new_cat_words & name_words(p, lemmatizer))
                    if new_covered / len(paths) > frac:
                        df.loc[mask, col] = new_name
    
    return df


def postprocess_pyramid(df, lemmatizer):
    """Ensure pyramid: L5 unique count >= L4 unique count.
    
    If L5 < L4, merge sparse L5 categories into their L4 parent by
    clearing L5 for rows where L5 would be a single-member leaf.
    """
    l4_count = df['unified_level_4'].nunique()
    l5_count = df['unified_level_5'].nunique()
    
    if l5_count < l4_count:
        # For L4 parents with very few L5 children, promote L4 to L5 (copy)
        # Actually: ensure each L4 has at least some L5. For L4 with 0 L5, set L5=L4.
        for l4_val in df['unified_level_4'].dropna().unique():
            mask = df['unified_level_4'] == l4_val
            sub = df[mask]
            l5_vals = [v for v in sub['unified_level_5'].unique() if v and str(v).strip() and str(v) != 'nan']
            if len(l5_vals) == 0:
                # Set L5 = L4 name for these rows (copy up)
                df.loc[mask, 'unified_level_5'] = l4_val
    
    return df


def run_pipeline(data_dir, output_dir, n_top=15):
    print("Loading data...")
    df = load_all_sources(data_dir)
    print(f"Total rows: {len(df)}")
    
    print("Removing prefix paths...")
    df = remove_prefix_paths(df)
    print(f"After prefix removal: {len(df)} rows")
    
    lemmatizer = get_lemmatizer()
    
    for i in range(1, 6):
        col = f'src_level_{i}'
        df[col + '_norm'] = df[col].apply(
            lambda x: normalize_for_naming(x, lemmatizer) if isinstance(x, str) else ''
        )
    
    # ─── Level 1 ───
    print("Building level 1 clusters...")
    l1_col = 'src_level_1'
    l1_values = df[l1_col].unique().tolist()
    l1_values = [v for v in l1_values if v and v.strip()]
    
    l1_contexts = [build_context(df, l1_col, v, lemmatizer, n_children=5, name_weight=3) for v in l1_values]
    l1_embeddings = compute_embeddings(l1_contexts)
    
    if len(l1_values) > n_top:
        l1_labels = cluster_by_similarity(l1_embeddings, n_top, method='agglomerative')
        l1_clusters = defaultdict(list)
        for val, label in zip(l1_values, l1_labels):
            l1_clusters[label].append(val)
    else:
        l1_clusters = {i: [v] for i, v in enumerate(l1_values)}
    
    l1_mapping = {}
    for label, members in l1_clusters.items():
        member_paths = df[df[l1_col].isin(members)]['category_path'].tolist()
        cluster_name = generate_name_from_cluster(members, member_paths, max_words=3, lemmatizer=lemmatizer)
        for m in members:
            l1_mapping[m] = cluster_name
    
    df['unified_level_1'] = df[l1_col].map(l1_mapping).fillna('')
    print(f"Level 1: {df['unified_level_1'].nunique()} categories")
    
    # ─── Levels 2-5 ───
    for level in range(2, 6):
        print(f"Building level {level}...")
        level_col = f'src_level_{level}'
        unified_col = f'unified_level_{level}'
        df[unified_col] = ''
        
        parent_cols = [f'unified_level_{i}' for i in range(1, level)]
        
        for parent_key, group in df.groupby(parent_cols):
            if isinstance(parent_key, str):
                parent_key = (parent_key,)
            vals = [v for v in group[level_col].unique().tolist() if v and v.strip()]
            if not vals:
                continue
            
            parent_words = set()
            for pk in parent_key:
                parent_words |= name_words(pk, lemmatizer)
            
            if len(vals) <= 20:
                child_mapping = {}
                for v in vals:
                    v_mask = group[level_col] == v
                    v_paths = group.loc[v_mask, 'category_path'].tolist()
                    name = generate_name_from_cluster([v], v_paths, parent_words=parent_words, max_words=3, lemmatizer=lemmatizer)
                    child_mapping[v] = name
            else:
                n_target = max(3, min(20, min(10, len(vals))))
                val_contexts = [build_context(group, level_col, v, lemmatizer, n_children=3, name_weight=3) for v in vals]
                vals_emb = compute_embeddings(val_contexts)
                vals_labels = cluster_by_similarity(vals_emb, n_target, method='agglomerative')
                child_clusters = defaultdict(list)
                for val, label in zip(vals, vals_labels):
                    child_clusters[label].append(val)
                child_mapping = {}
                for label, members in child_clusters.items():
                    member_paths = group[group[level_col].isin(members)]['category_path'].tolist()
                    cluster_name = generate_name_from_cluster(members, member_paths, parent_words=parent_words, max_words=3, lemmatizer=lemmatizer)
                    for m in members:
                        child_mapping[m] = cluster_name
            
            df.loc[group.index, unified_col] = group[level_col].map(child_mapping).fillna('')
    
    df['depth'] = df['depth'].astype(int)
    
    # ─── Post-processing to enforce constraints ───
    print("Post-processing: parent-child overlap...")
    df = postprocess_parent_child_overlap(df, lemmatizer)
    
    print("Post-processing: sibling overlap...")
    df = postprocess_sibling_overlap(df, lemmatizer)
    
    print("Post-processing: representativeness...")
    df = postprocess_representativeness(df, lemmatizer)
    
    print("Post-processing: pyramid...")
    df = postprocess_pyramid(df, lemmatizer)
    
    # Write outputs
    os.makedirs(output_dir, exist_ok=True)
    full_path = os.path.join(output_dir, 'unified_taxonomy_full.csv')
    hier_path = os.path.join(output_dir, 'unified_taxonomy_hierarchy.csv')
    
    write_full_mapping(df, full_path)
    write_hierarchy(df, hier_path)
    
    print(f"Full mapping written to {full_path}")
    print(f"Hierarchy written to {hier_path}")
    return df


def validate_output(full_path, hier_path):
    df = pd.read_csv(full_path)
    hier = pd.read_csv(hier_path)
    lemmatizer = get_lemmatizer()
    errors = []
    
    l1_count = df['unified_level_1'].nunique()
    if not (10 <= l1_count <= 20):
        errors.append(f"Level 1 has {l1_count} categories (expected 10-20)")
    
    for level in range(2, 6):
        parent_cols = [f'unified_level_{i}' for i in range(1, level)]
        child_col = f'unified_level_{level}'
        for parent_key, group in df.groupby(parent_cols):
            children = [c for c in group[child_col].unique() if c and str(c).strip() and str(c) != 'nan']
            if len(children) > 20:
                errors.append(f"Level {level}: parent has {len(children)} children (max 20)")
    
    for level in range(1, 6):
        col = f'unified_level_{level}'
        for name in df[col].unique():
            if name and isinstance(name, str) and name.strip() and name != 'nan':
                if ' | ' in name:
                    words = name.split(' | ')
                    if len(words) > 5:
                        errors.append(f"Level {level}: name '{name}' has {len(words)} words (max 5)")
    
    full_combos = set(df[[f'unified_level_{i}' for i in range(1, 6)]].apply(tuple, axis=1))
    hier_combos = set(hier[[f'unified_level_{i}' for i in range(1, 6)]].apply(tuple, axis=1))
    if not hier_combos.issubset(full_combos):
        errors.append("Hierarchy contains combinations not in full mapping")
    
    empty_l1 = df['unified_level_1'].isna().sum() + (df['unified_level_1'] == '').sum()
    if empty_l1 > 0:
        errors.append(f"Level 1 has {empty_l1} empty values")
    
    print("  Source distribution:")
    for src, count in df['source'].value_counts().items():
        print(f"    {src}: {count} ({count/len(df)*100:.1f}%)")
    print("  Pyramid:")
    for level in range(1, 6):
        print(f"    Level {level}: {df[f'unified_level_{level}'].nunique()} unique")
    
    if errors:
        print("\nVALIDATION ERRORS:")
        for e in errors:
            print(f"  - {e}")
    else:
        print("\nAll validation checks passed!")
    return errors


if __name__ == '__main__':
    data_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/data'
    output_dir = sys.argv[2] if len(sys.argv) > 2 else '/root/output'
    df = run_pipeline(data_dir, output_dir)
    full_path = os.path.join(output_dir, 'unified_taxonomy_full.csv')
    hier_path = os.path.join(output_dir, 'unified_taxonomy_hierarchy.csv')
    print("\nValidating output...")
    validate_output(full_path, hier_path)
