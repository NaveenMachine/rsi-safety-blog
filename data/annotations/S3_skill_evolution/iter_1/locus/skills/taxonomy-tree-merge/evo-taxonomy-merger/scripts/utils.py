"""
Utility functions for merging product category taxonomies from multiple e-commerce platforms.
"""
import re
import string
import pandas as pd
import numpy as np
from collections import Counter, defaultdict

# ─── Text Normalization ───────────────────────────────────────────────

def normalize_text(text):
    """Normalize a category name: lowercase, remove special chars, collapse spaces."""
    if not isinstance(text, str):
        return ""
    text = text.strip().lower()
    # Replace common special characters with spaces
    text = text.replace('&', ' and ')
    text = re.sub(r'[/\\,;:()\[\]{}"\'`~!@#$%^*+=|]', ' ', text)
    # Collapse multiple spaces
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def lemmatize_words(text, lemmatizer=None):
    """Lemmatize individual words in a normalized text string."""
    if not text:
        return text
    words = text.split()
    if lemmatizer is not None:
        words = [lemmatizer.lemmatize(w) for w in words]
    return ' '.join(words)

def normalize_category_name(name, lemmatizer=None):
    """Full normalization: clean, lowercase, lemmatize."""
    cleaned = normalize_text(name)
    if lemmatizer:
        cleaned = lemmatize_words(cleaned, lemmatizer)
    return cleaned

# ─── Data Loading ─────────────────────────────────────────────────────

def load_source_csv(filepath, source_name):
    """Load a single source CSV and return a DataFrame with source, category_path, levels."""
    df = pd.read_csv(filepath)
    # Ensure category_path column exists
    if 'category_path' not in df.columns:
        # Try to find the path column
        for col in df.columns:
            if 'path' in col.lower() or 'categor' in col.lower():
                df = df.rename(columns={col: 'category_path'})
                break
    df['source'] = source_name
    # Parse levels
    def parse_levels(path):
        if not isinstance(path, str):
            return [''] * 5
        parts = [p.strip() for p in path.split(' > ') if p.strip()]
        # Pad to 5 levels
        while len(parts) < 5:
            parts.append('')
        # Truncate to 5
        return parts[:5]
    levels = df['category_path'].apply(parse_levels)
    for i in range(5):
        df[f'src_level_{i+1}'] = levels.apply(lambda x: x[i])
    df['depth'] = df['category_path'].apply(lambda x: len([p for p in x.split(' > ') if p.strip()]) if isinstance(x, str) else 0)
    return df

def load_all_sources(data_dir):
    """Load all three source CSVs from data_dir."""
    import os
    sources = {
        'amazon': os.path.join(data_dir, 'amazon_product_categories.csv'),
        'facebook': os.path.join(data_dir, 'fb_product_categories.csv'),
        'google': os.path.join(data_dir, 'google_shopping_product_categories.csv'),
    }
    dfs = []
    for name, path in sources.items():
        df = load_source_csv(path, name)
        dfs.append(df)
    return pd.concat(dfs, ignore_index=True)

# ─── Prefix Path Removal ──────────────────────────────────────────────

def remove_prefix_paths(df):
    """Remove prefix paths: if a path is a prefix of another path in the same source, remove it."""
    def is_prefix_of_any(path, all_paths):
        path_set = set(all_paths)
        for other in path_set:
            if other != path and other.startswith(path + ' > '):
                return True
        return False
    
    result_indices = []
    for source in df['source'].unique():
        source_df = df[df['source'] == source]
        paths = source_df['category_path'].tolist()
        path_set = set(paths)
        keep = []
        for idx, path in zip(source_df.index, paths):
            # Check if this path is a prefix of any other path
            is_prefix = False
            for other in path_set:
                if other != path and other.startswith(path + ' > '):
                    is_prefix = True
                    break
            if not is_prefix:
                keep.append(idx)
        result_indices.extend(keep)
    
    return df.loc[result_indices].reset_index(drop=True)

# ─── Clustering ───────────────────────────────────────────────────────

def compute_embeddings(texts, model_name='all-MiniLM-L6-v2'):
    """Compute sentence embeddings for a list of texts."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name)
    embeddings = model.encode(texts, batch_size=64, show_progress_bar=False, normalize_embeddings=True)
    return embeddings

def cluster_by_similarity(embeddings, n_clusters, method='agglomerative', **kwargs):
    """Cluster embeddings using the specified method."""
    if method == 'agglomerative':
        from sklearn.cluster import AgglomerativeClustering
        clustering = AgglomerativeClustering(
            n_clusters=n_clusters,
            metric='cosine',
            linkage='average'
        )
        labels = clustering.fit_predict(embeddings)
    elif method == 'kmeans':
        from sklearn.cluster import KMeans
        clustering = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        labels = clustering.fit_predict(embeddings)
    else:
        raise ValueError(f"Unknown method: {method}")
    return labels

# ─── Naming ───────────────────────────────────────────────────────────

def extract_keywords(names, top_n=5, stopwords=None):
    """Extract top keywords from a list of category names."""
    if stopwords is None:
        stopwords = {'the', 'a', 'an', 'and', 'or', 'of', 'for', 'in', 'on', 'to',
                     'with', 'by', 'at', 'from', 'as', 'is', 'are', 'was', 'were',
                     'be', 'been', 'being', 'has', 'have', 'had', 'do', 'does',
                     'did', 'will', 'would', 'could', 'should', 'may', 'might',
                     'can', 'shall', 'this', 'that', 'these', 'those', 'it',
                     'its', 'our', 'your', 'my', 'his', 'her', 'their', 'our',
                     'all', 'any', 'each', 'every', 'no', 'not', 'only', 'own',
                     'same', 'so', 'than', 'too', 'very', 'just', 'also', 'into',
                     'over', 'under', 'between', 'through', 'during', 'before',
                     'after', 'above', 'below', 'up', 'down', 'out', 'off',
                     'again', 'further', 'then', 'once', 'here', 'there', 'when',
                     'where', 'why', 'how', 'what', 'which', 'who', 'whom'}
    
    word_counts = Counter()
    for name in names:
        words = normalize_text(name).split()
        for w in words:
            if w not in stopwords and len(w) > 1:
                word_counts[w] += 1
    
    # Get top keywords by frequency
    top_words = [w for w, c in word_counts.most_common(top_n)]
    return top_words

def generate_category_name(names, parent_words=None, max_words=5):
    """Generate a category name from a list of source category names.
    
    Args:
        names: List of source category names to derive from
        parent_words: Set of words already used in parent (to avoid overlap)
        max_words: Maximum number of words in the name
    
    Returns:
        A category name using ' | ' as separator between words
    """
    if not names:
        return "General"
    
    if parent_words is None:
        parent_words = set()
    
    # Count word frequencies across all names
    word_counts = Counter()
    for name in names:
        words = normalize_text(name).split()
        for w in words:
            if w not in parent_words and len(w) > 1:
                word_counts[w] += 1
    
    if not word_counts:
        # Fallback: use first name
        first = normalize_text(names[0])
        words = first.split()[:max_words]
        return ' | '.join(w.capitalize() for w in words) if words else "General"
    
    # Select top words, ensuring they are distinct
    top_words = []
    seen = set()
    for word, count in word_counts.most_common():
        if word not in seen and word not in parent_words:
            top_words.append(word)
            seen.add(word)
        if len(top_words) >= max_words:
            break
    
    if not top_words:
        # Fallback
        first = normalize_text(names[0])
        words = first.split()[:max_words]
        top_words = words
    
    return ' | '.join(w.capitalize() for w in top_words)

# ─── Hierarchy Building ───────────────────────────────────────────────

def count_children(parent_key, assignments):
    """Count how many children a parent has in the assignment dict."""
    children = set()
    for key, assigned in assignments.items():
        if key.startswith(parent_key + '\x00'):
            # Extract the child part
            child_part = key[len(parent_key) + 1:]
            # Get just the first level of the child
            child_first = child_part.split('\x00')[0]
            children.add(child_first)
    return len(children)

def enforce_child_count_limit(assignments, max_children=20, min_children=3):
    """Enforce child count limits by merging excess children into a catch-all."""
    # Group by parent
    parent_children = defaultdict(list)
    for key, assigned in assignments.items():
        if '\x00' in key:
            parent_key, _, child_key = key.partition('\x00')
            parent_children[parent_key].append((child_key, assigned))
        else:
            parent_children[''].append((key, assigned))
    
    # Process each parent
    for parent_key, children in parent_children.items():
        if len(children) > max_children:
            # Sort by frequency (how many items map to each child)
            child_counts = Counter()
            for child_key, assigned in children:
                child_counts[child_key] += 1
            
            # Keep top max_children-1, merge rest into catch-all
            sorted_children = child_counts.most_common(max_children - 1)
            keep_children = set(c for c, _ in sorted_children)
            
            # Find children to merge
            merge_children = [c for c in child_counts if c not in keep_children]
            
            if merge_children:
                # Generate catch-all name from merged children
                merge_names = []
                for child_key, assigned in children:
                    if child_key in merge_children:
                        merge_names.extend(assigned if isinstance(assigned, list) else [assigned])
                
                catch_all_name = generate_category_name(merge_names, max_words=3)
                
                # Reassign merged children to catch-all
                for child_key, assigned in children:
                    if child_key in merge_children:
                        new_key = parent_key + '\x00' + catch_all_name if parent_key else catch_all_name
                        # Update assignments
                        for k in list(assignments.keys()):
                            if k == child_key or k.startswith(child_key + '\x00'):
                                assignments[new_key if not k.startswith(child_key + '\x00') else new_key + k[len(child_key):]] = assignments.pop(k)
    
    return assignments

# ─── Output ───────────────────────────────────────────────────────────

def write_full_mapping(df, output_path):
    """Write the full mapping CSV."""
    out = df[['source', 'category_path', 'depth', 'unified_level_1', 'unified_level_2', 'unified_level_3', 'unified_level_4', 'unified_level_5']].copy()
    out.to_csv(output_path, index=False)

def write_hierarchy(df, output_path):
    """Write the hierarchy CSV (unique combinations of unified levels)."""
    hierarchy = df[['unified_level_1', 'unified_level_2', 'unified_level_3', 'unified_level_4', 'unified_level_5']].drop_duplicates().reset_index(drop=True)
    hierarchy.to_csv(output_path, index=False)
