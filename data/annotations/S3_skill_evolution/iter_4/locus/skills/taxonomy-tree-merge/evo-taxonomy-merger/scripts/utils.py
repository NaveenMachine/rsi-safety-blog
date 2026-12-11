import pandas as pd
import numpy as np
import re
import os
import time
from collections import Counter, defaultdict
from typing import List, Dict, Tuple, Optional, Set

# ===================== PREPROCESSING =====================

def normalize_text(text: str) -> str:
    if not text or not isinstance(text, str):
        return ""
    text = text.strip()
    text = text.replace('&', ' and ')
    text = text.replace("'", " ")
    text = text.replace('-', ' ')
    text = text.replace('/', ' ')
    text = text.replace(',', ' ')
    text = text.replace('(', ' ')
    text = text.replace(')', ' ')
    text = text.replace('|', ' ')
    text = text.replace(':', ' ')
    text = re.sub(r'\s+', ' ', text).strip()
    return text.lower()

def lemmatize_words(text: str) -> str:
    try:
        from nltk.stem import WordNetLemmatizer
        lemmatizer = WordNetLemmatizer()
        words = text.split()
        lemmatized = [lemmatizer.lemmatize(w) for w in words]
        return ' '.join(lemmatized)
    except Exception:
        return text

def clean_category_name(name: str) -> str:
    cleaned = normalize_text(name)
    cleaned = lemmatize_words(cleaned)
    return cleaned.strip()

def load_source_data(filepath: str, source_name: str) -> pd.DataFrame:
    df = pd.read_csv(filepath)
    if 'category_path' not in df.columns:
        raise ValueError(f"{filepath} missing category_path column")
    df['source'] = source_name
    df['category_path'] = df['category_path'].astype(str).str.strip()
    for i in range(1, 10):
        df[f'level_{i}'] = df['category_path'].str.split(' > ').str[i-1].apply(
            lambda x: str(x).strip() if pd.notna(x) and str(x).strip() != '' else ''
        )
    df['depth'] = df['category_path'].str.split(' > ').apply(len)
    return df

def get_leaf_paths(df: pd.DataFrame) -> pd.DataFrame:
    paths = set(df['category_path'].tolist())
    to_keep = set()
    for path in paths:
        is_prefix = False
        for other in paths:
            if other != path and other.startswith(path + ' > '):
                is_prefix = True
                break
        if not is_prefix:
            to_keep.add(path)
    return df[df['category_path'].isin(to_keep)].reset_index(drop=True)

# ===================== EMBEDDING =====================

def compute_embeddings(texts: List[str], model_name: str = 'all-MiniLM-L6-v2',
                       batch_size: int = 128) -> np.ndarray:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name)
    embeddings = model.encode(texts, batch_size=batch_size, show_progress_bar=False,
                              normalize_embeddings=True)
    return embeddings

# ===================== CLUSTERING =====================

def cluster_by_similarity(embeddings: np.ndarray, n_clusters: int,
                          method: str = 'average') -> List[int]:
    from sklearn.cluster import AgglomerativeClustering
    if n_clusters >= len(embeddings):
        return list(range(len(embeddings)))
    clustering = AgglomerativeClustering(
        n_clusters=n_clusters, metric='cosine', linkage=method
    )
    labels = clustering.fit_predict(embeddings)
    return labels.tolist()

def jaccard_similarity(set1: set, set2: set) -> float:
    if not set1 and not set2:
        return 1.0
    intersection = set1 & set2
    union = set1 | set2
    if not union:
        return 1.0
    return len(intersection) / len(union)

def word_overlap(name1: str, name2: str) -> float:
    words1 = set(normalize_text(name1).split())
    words2 = set(normalize_text(name2).split())
    return jaccard_similarity(words1, words2)

# ===================== NAMING =====================

def generate_category_name(member_names: List[str], parent_name: str = '',
                           max_words: int = 5) -> str:
    if not member_names:
        return "General"
    word_counts = Counter()
    for name in member_names:
        words = set(normalize_text(name).split())
        for w in words:
            if len(w) > 1:
                word_counts[w] += 1
    if not word_counts:
        return "General"
    parent_words = set(normalize_text(parent_name).split()) if parent_name else set()
    scored = []
    for w, c in word_counts.items():
        parent_penalty = 0.2 if w in parent_words else 1.0
        score = c * parent_penalty
        scored.append((w, score, c))
    scored.sort(key=lambda x: (-x[1], -x[2], x[0]))
    selected = []
    covered_members = set()
    member_word_sets = [set(normalize_text(m).split()) for m in member_names]
    for w, score, c in scored:
        if len(selected) >= max_words:
            break
        new_coverage = sum(1 for i, mw in enumerate(member_word_sets)
                          if w in mw and i not in covered_members)
        if new_coverage > 0 or len(selected) == 0:
            selected.append(w)
            for i, mw in enumerate(member_word_sets):
                if w in mw:
                    covered_members.add(i)
    if not selected:
        return "General"
    coverage = len(covered_members) / len(member_names)
    if coverage < 0.7 and len(selected) < max_words:
        for w, score, c in scored:
            if w in selected:
                continue
            if len(selected) >= max_words:
                break
            new_coverage = sum(1 for i, mw in enumerate(member_word_sets)
                              if w in mw and i not in covered_members)
            if new_coverage > 0:
                selected.append(w)
                for i, mw in enumerate(member_word_sets):
                    if w in mw:
                        covered_members.add(i)
    name = ' | '.join(selected)
    name = name.title()
    return name

def check_representativeness(name: str, member_names: List[str],
                              threshold: float = 0.7) -> float:
    name_words = set(normalize_text(name).split())
    if not name_words:
        return 0.0
    covered = 0
    for member in member_names:
        member_words = set(normalize_text(member).split())
        if name_words & member_words:
            covered += 1
    return covered / len(member_names) if member_names else 0.0

# ===================== TAXONOMY BUILDING =====================

def build_unified_taxonomy(combined: pd.DataFrame, model_name: str = 'all-MiniLM-L6-v2',
                           n_top: int = 15, max_children: int = 20) -> pd.DataFrame:
    for level in range(1, 6):
        col = f'level_{level}'
        combined[f'clean_{col}'] = combined[col].apply(
            lambda x: clean_category_name(str(x)) if pd.notna(x) and str(x).strip() else ''
        )
    
    # LEVEL 1
    top_names = sorted(set(n for n in combined['clean_level_1'] if n))
    print(f"Level 1: {len(top_names)} unique top-level names")
    top_embeddings = compute_embeddings(top_names, model_name)
    n_top_clusters = min(max(n_top, 10), len(top_names))
    if len(top_names) > n_top_clusters:
        top_labels = cluster_by_similarity(top_embeddings, n_top_clusters)
    else:
        top_labels = list(range(len(top_names)))
    
    top_cluster_members = defaultdict(list)
    for i, name in enumerate(top_names):
        top_cluster_members[top_labels[i]].append(name)
    top_cluster_names = {}
    for cid, members in top_cluster_members.items():
        top_cluster_names[cid] = generate_category_name(members, parent_name='', max_words=5)
    name_to_cid = {name: top_labels[i] for i, name in enumerate(top_names)}
    combined['unified_level_1'] = combined['clean_level_1'].apply(
        lambda x: top_cluster_names[name_to_cid[x]] if x in name_to_cid else ''
    )
    print(f"Level 1: {len(top_cluster_names)} unified categories")
    
    # LEVELS 2-5
    for level in range(2, 6):
        col = f'level_{level}'
        clean_col = f'clean_{col}'
        parent_col = f'unified_level_{level-1}'
        unified_col = f'unified_level_{level}'
        combined[unified_col] = ''
        
        all_unique_names = set()
        for _, group in combined.groupby(parent_col):
            valid = group[clean_col][group[clean_col] != '']
            all_unique_names.update(valid.unique())
        all_unique_names = sorted(all_unique_names)
        
        if not all_unique_names:
            continue
        
        print(f"Level {level}: embedding {len(all_unique_names)} unique names...")
        level_embeddings = compute_embeddings(all_unique_names, model_name)
        name_to_emb_idx = {name: i for i, name in enumerate(all_unique_names)}
        
        for parent_name, group in combined.groupby(parent_col):
            if group.empty:
                continue
            names_in_group = group[clean_col]
            valid_mask = names_in_group != ''
            valid_group = group[valid_mask]
            if valid_group.empty:
                continue
            unique_names = list(set(names_in_group[valid_mask]))
            
            if len(unique_names) < 3:
                pass
            elif len(unique_names) <= max_children:
                for name in unique_names:
                    mask = names_in_group == name
                    cat_name = generate_category_name([name], parent_name=parent_name, max_words=5)
                    combined.loc[group[mask].index, unified_col] = cat_name
            else:
                emb_indices = [name_to_emb_idx[n] for n in unique_names]
                sub_embeddings = level_embeddings[emb_indices]
                n_clusters = min(max_children, len(unique_names))
                n_clusters = max(n_clusters, 3)
                labels = cluster_by_similarity(sub_embeddings, n_clusters)
                
                cluster_members = defaultdict(list)
                for i, name in enumerate(unique_names):
                    cluster_members[labels[i]].append(name)
                cluster_names = {}
                for cid, members in cluster_members.items():
                    cluster_names[cid] = generate_category_name(members, parent_name=parent_name, max_words=5)
                for name in unique_names:
                    mask = names_in_group == name
                    cid = labels[unique_names.index(name)]
                    combined.loc[group[mask].index, unified_col] = cluster_names[cid]
        
        n_unified = combined[unified_col].nunique()
        print(f"Level {level}: {n_unified} unified categories")
    
    # POST-PROCESSING: fix >20 and <3 iteratively
    for _iter in range(5):
        fixed_any = False
        
        # Fix >20 children
        for level in range(1, 5):
            parent_col = f'unified_level_{level}'
            child_col = f'unified_level_{level+1}'
            mask = combined[child_col].fillna('') != ''
            subset = combined[mask]
            if subset.empty:
                continue
            child_counts = subset.groupby(parent_col)[child_col].nunique()
            large_parents = child_counts[child_counts > 20].index.tolist()
            for lp in large_parents:
                lp_group = combined[(combined[parent_col] == lp) & mask]
                unique_children = lp_group[child_col].unique().tolist()
                if len(unique_children) > 20:
                    ch_embs = compute_embeddings([str(c) for c in unique_children], model_name)
                    new_labels = cluster_by_similarity(ch_embs, 20)
                    ch_clusters = defaultdict(list)
                    for i, c in enumerate(unique_children):
                        ch_clusters[new_labels[i]].append(c)
                    cluster_names = {}
                    for cid, members in ch_clusters.items():
                        cluster_names[cid] = generate_category_name(members, parent_name=str(lp), max_words=5)
                    # Ensure unique cluster names (avoid collisions)
                    existing = set(lp_group[child_col].unique().tolist())
                    final_names = {}
                    for cid, cname in cluster_names.items():
                        if cname in existing and cname not in [str(c) for c in unique_children]:
                            # Add suffix to avoid collision
                            suffix = 2
                            while f"{cname} {suffix}" in existing:
                                suffix += 1
                            cname = f"{cname} {suffix}"
                        final_names[cid] = cname
                    for c in unique_children:
                        cid = new_labels[unique_children.index(c)]
                        m = (combined[parent_col] == lp) & (combined[child_col] == c)
                        combined.loc[m, child_col] = final_names[cid]
                    fixed_any = True
                    print(f"  Fixed >20 children for level {level} parent '{str(lp)[:30]}'")
        
        # Fix <3 children: merge small parents into sibling
        for level in range(2, 6):
            child_col = f'unified_level_{level}'
            parent_col = f'unified_level_{level-1}'
            mask = combined[child_col].fillna('') != ''
            subset = combined[mask]
            if subset.empty:
                continue
            child_counts = subset.groupby(parent_col)[child_col].nunique()
            small_parents = child_counts[child_counts < 3].index.tolist()
            for sp in small_parents:
                sp_str = str(sp)
                all_parents = [str(p) for p in subset[parent_col].unique().tolist()]
                if len(all_parents) < 2:
                    continue
                parent_embs = compute_embeddings(all_parents, model_name)
                parent_emb_map = {p: i for i, p in enumerate(all_parents)}
                if sp_str not in parent_emb_map:
                    continue
                sp_idx = parent_emb_map[sp_str]
                best_sim = -2
                best_target = None
                for op in all_parents:
                    if op == sp_str:
                        continue
                    op_idx = parent_emb_map[op]
                    sim = float(np.dot(parent_embs[sp_idx], parent_embs[op_idx]))
                    if sim > best_sim:
                        best_sim = sim
                        best_target = op
                if best_target:
                    sp_children = combined[(combined[parent_col] == sp) & mask][child_col].unique().tolist()
                    bt_children = combined[(combined[parent_col] == best_target) & mask][child_col].unique().tolist()
                    if bt_children:
                        all_ch = [str(c) for c in sp_children + bt_children]
                        ch_embs = compute_embeddings(all_ch, model_name)
                        for i, sc in enumerate(sp_children):
                            sc_emb = ch_embs[i]
                            best_c_sim = -2
                            best_c = str(bt_children[0])
                            for j, bc in enumerate(bt_children):
                                bc_emb = ch_embs[len(sp_children) + j]
                                sim = float(np.dot(sc_emb, bc_emb))
                                if sim > best_c_sim:
                                    best_c_sim = sim
                                    best_c = str(bc)
                            m = (combined[parent_col] == sp) & (combined[child_col] == sc)
                            combined.loc[m, parent_col] = best_target
                            combined.loc[m, child_col] = best_c
                        fixed_any = True
        
        if not fixed_any:
            break
    
    for level in range(1, 6):
        combined.drop(columns=[f'clean_level_{level}'], inplace=True, errors='ignore')
    return combined

# ===================== OUTPUT =====================

def write_full_taxonomy(df: pd.DataFrame, output_path: str) -> pd.DataFrame:
    output_df = pd.DataFrame({
        'source': df['source'],
        'category_path': df['category_path'],
        'depth': df['depth'],
        'unified_level_1': df['unified_level_1'].fillna(''),
        'unified_level_2': df['unified_level_2'].fillna(''),
        'unified_level_3': df['unified_level_3'].fillna(''),
        'unified_level_4': df['unified_level_4'].fillna(''),
        'unified_level_5': df['unified_level_5'].fillna('')
    })
    output_df.to_csv(output_path, index=False)
    return output_df

def write_hierarchy(output_df: pd.DataFrame, output_path: str) -> pd.DataFrame:
    level_cols = ['unified_level_1', 'unified_level_2', 'unified_level_3',
                  'unified_level_4', 'unified_level_5']
    hierarchy = output_df[level_cols].drop_duplicates().reset_index(drop=True)
    hierarchy.to_csv(output_path, index=False)
    return hierarchy

# ===================== VALIDATION =====================

def validate_taxonomy(full_df: pd.DataFrame, hierarchy_df: pd.DataFrame) -> Dict:
    issues = []
    top_count = full_df['unified_level_1'].nunique()
    if not (10 <= top_count <= 20):
        issues.append(f"Top-level count {top_count} not in [10, 20]")
    
    for level in range(1, 5):
        parent_col = f'unified_level_{level}'
        child_col = f'unified_level_{level+1}'
        mask = full_df[child_col].fillna('') != ''
        subset = full_df[mask]
        if subset.empty:
            continue
        grouped = subset.groupby(parent_col)[child_col].nunique()
        for parent, count in grouped.items():
            if count > 20:
                issues.append(f"Level {level} parent '{parent[:30]}' has {count} children (>20)")
            elif count < 3:
                issues.append(f"Level {level} parent '{parent[:30]}' has {count} children (<3)")
    
    for col in ['unified_level_1', 'unified_level_2', 'unified_level_3',
                'unified_level_4', 'unified_level_5']:
        for name in full_df[col].dropna().unique():
            if name:
                words = name.split(' | ')
                if len(words) > 5:
                    issues.append(f"Name '{name[:40]}' has {len(words)} words (>5)")
    
    source_counts = full_df['source'].value_counts()
    total = len(full_df)
    for source, count in source_counts.items():
        pct = count / total
        if pct < 0.15 or pct > 0.50:
            issues.append(f"Source '{source}' has {pct:.1%} of rows")
    
    return {'issues': issues, 'top_count': top_count,
            'source_distribution': dict(source_counts),
            'total_rows': total}


def post_fix_output(full_df: pd.DataFrame, model_name: str = 'all-MiniLM-L6-v2') -> pd.DataFrame:
    """Direct post-fix for remaining >20 and <3 issues."""
    for _iter in range(5):
        fixed_any = False
        
        # Fix >20 children
        for level in range(1, 5):
            parent_col = f'unified_level_{level}'
            child_col = f'unified_level_{level+1}'
            mask = full_df[child_col].fillna('') != ''
            subset = full_df[mask]
            if subset.empty:
                continue
            child_counts = subset.groupby(parent_col)[child_col].nunique()
            large_parents = child_counts[child_counts > 20].index.tolist()
            for lp in large_parents:
                lp_idx = full_df[(full_df[parent_col] == lp) & mask].index
                unique_children = full_df.loc[lp_idx, child_col].unique().tolist()
                if len(unique_children) <= 20:
                    continue
                ch_embs = compute_embeddings([str(c) for c in unique_children], model_name)
                new_labels = cluster_by_similarity(ch_embs, 20)
                ch_clusters = defaultdict(list)
                for i, c in enumerate(unique_children):
                    ch_clusters[new_labels[i]].append(c)
                cluster_names = {}
                for cid, members in ch_clusters.items():
                    cluster_names[cid] = generate_category_name(members, parent_name=str(lp), max_words=5)
                # Ensure unique names
                used_names = set()
                for cid in cluster_names:
                    nm = cluster_names[cid]
                    base = nm
                    k = 2
                    while nm in used_names:
                        nm = f"{base} {k}"
                        k += 1
                    cluster_names[cid] = nm
                    used_names.add(nm)
                for c in unique_children:
                    cid = new_labels[unique_children.index(c)]
                    cidx = full_df[(full_df[parent_col] == lp) & (full_df[child_col] == c)].index
                    full_df.loc[cidx, child_col] = cluster_names[cid]
                fixed_any = True
                print(f"  Post-fix >20: level {level} parent '{str(lp)[:30]}' -> {len(cluster_names)} children")
        
        # Fix <3 children
        for level in range(2, 6):
            child_col = f'unified_level_{level}'
            parent_col = f'unified_level_{level-1}'
            mask = full_df[child_col].fillna('') != ''
            subset = full_df[mask]
            if subset.empty:
                continue
            child_counts = subset.groupby(parent_col)[child_col].nunique()
            small_parents = child_counts[child_counts < 3].index.tolist()
            for sp in small_parents:
                sp_str = str(sp)
                all_parents = [str(p) for p in subset[parent_col].unique().tolist()]
                if len(all_parents) < 2:
                    continue
                parent_embs = compute_embeddings(all_parents, model_name)
                parent_emb_map = {p: i for i, p in enumerate(all_parents)}
                if sp_str not in parent_emb_map:
                    continue
                sp_idx = parent_emb_map[sp_str]
                best_sim = -2
                best_target = None
                for op in all_parents:
                    if op == sp_str:
                        continue
                    op_idx = parent_emb_map[op]
                    sim = float(np.dot(parent_embs[sp_idx], parent_embs[op_idx]))
                    if sim > best_sim:
                        best_sim = sim
                        best_target = op
                if best_target:
                    sp_idx = full_df[(full_df[parent_col] == sp) & mask].index
                    sp_children = full_df.loc[sp_idx, child_col].unique().tolist()
                    bt_idx = full_df[(full_df[parent_col] == best_target) & mask].index
                    bt_children = full_df.loc[bt_idx, child_col].unique().tolist()
                    if bt_children:
                        all_ch = [str(c) for c in sp_children + bt_children]
                        ch_embs = compute_embeddings(all_ch, model_name)
                        for i, sc in enumerate(sp_children):
                            sc_emb = ch_embs[i]
                            best_c_sim = -2
                            best_c = str(bt_children[0])
                            for j, bc in enumerate(bt_children):
                                bc_emb = ch_embs[len(sp_children) + j]
                                sim = float(np.dot(sc_emb, bc_emb))
                                if sim > best_c_sim:
                                    best_c_sim = sim
                                    best_c = str(bc)
                            sc_idx = full_df[(full_df[parent_col] == sp) & (full_df[child_col] == sc)].index
                            full_df.loc[sc_idx, parent_col] = best_target
                            full_df.loc[sc_idx, child_col] = best_c
                        fixed_any = True
                        print(f"  Post-fix <3: level {level} parent '{sp_str[:30]}' -> '{best_target[:30]}'")
        
        if not fixed_any:
            break
    
    return full_df


# ===================== END-TO-END PIPELINE =====================

def run_taxonomy_pipeline(input_dir: str, output_dir: str,
                           model_name: str = 'all-MiniLM-L6-v2',
                           n_top: int = 15,
                           max_children: int = 20) -> Dict:
    os.makedirs(output_dir, exist_ok=True)
    t_start = time.time()
    
    source_files = {
        'amazon': os.path.join(input_dir, 'amazon_product_categories.csv'),
        'facebook': os.path.join(input_dir, 'fb_product_categories.csv'),
        'google': os.path.join(input_dir, 'google_shopping_product_categories.csv')
    }
    
    all_dfs = []
    for source, filepath in source_files.items():
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Missing input file: {filepath}")
        df = load_source_data(filepath, source)
        all_dfs.append(df)
        print(f"  {source}: {len(df)} rows")
    
    combined = pd.concat(all_dfs, ignore_index=True)
    print(f"Loaded {len(combined)} total rows")
    
    combined = get_leaf_paths(combined)
    print(f"After removing prefix paths: {len(combined)} leaf rows")
    
    combined = build_unified_taxonomy(combined, model_name, n_top, max_children)
    
    full_path = os.path.join(output_dir, 'unified_taxonomy_full.csv')
    hier_path = os.path.join(output_dir, 'unified_taxonomy_hierarchy.csv')
    
    # Post-fix remaining issues
    combined = post_fix_output(combined, model_name)
    
    full_df = write_full_taxonomy(combined, full_path)
    hier_df = write_hierarchy(full_df, hier_path)
    
    print(f"Wrote {len(full_df)} rows to {full_path}")
    print(f"Wrote {len(hier_df)} rows to {hier_path}")
    
    validation = validate_taxonomy(full_df, hier_df)
    print(f"\nValidation: {len(validation['issues'])} issues")
    for issue in validation['issues'][:15]:
        print(f"  - {issue}")
    
    elapsed = time.time() - t_start
    print(f"\nTotal time: {elapsed:.1f}s")
    return validation

if __name__ == '__main__':
    import sys
    input_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/data'
    output_dir = sys.argv[2] if len(sys.argv) > 2 else '/root/output'
    result = run_taxonomy_pipeline(input_dir, output_dir)
    print(f"\nDone. {len(result['issues'])} validation issues found.")
