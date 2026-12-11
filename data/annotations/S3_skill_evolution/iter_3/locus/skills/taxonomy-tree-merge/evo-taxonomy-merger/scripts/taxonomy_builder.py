"""Core taxonomy construction module - recursive hierarchical approach.

Functions:
- cluster_items(embeddings, n_clusters): cluster using agglomerative clustering
- group_by_label(indices, labels): group indices by cluster label
- enforce_child_count(groups, max_children, min_children): merge excess children
- build_taxonomy(df, embeddings, max_depth): build full 5-level taxonomy
"""
import numpy as np
import pandas as pd
from collections import defaultdict
from sklearn.cluster import AgglomerativeClustering
from naming import name_cluster, word_overlap, coverage_ratio, remove_parent_words
from preprocess import normalize_and_lemmatize, split_path


def cluster_items(embeddings, n_clusters):
    """Cluster items using agglomerative clustering with cosine distance."""
    n = len(embeddings)
    if n <= n_clusters:
        return np.arange(n)
    clustering = AgglomerativeClustering(
        n_clusters=n_clusters,
        metric='cosine',
        linkage='average'
    )
    return clustering.fit_predict(embeddings)


def group_by_label(indices, labels):
    """Group indices by their cluster labels. Returns dict: label -> list of indices."""
    groups = defaultdict(list)
    for idx, label in zip(indices, labels):
        groups[label].append(idx)
    return dict(groups)


def enforce_child_count(groups, max_children=20, min_children=3):
    """Enforce max children by merging smallest clusters into a catch-all."""
    if len(groups) <= max_children:
        return groups
    sorted_groups = sorted(groups.items(), key=lambda x: len(x[1]))
    keep_count = max_children - 1
    if keep_count < min_children:
        keep_count = min_children
    keep = sorted_groups[-keep_count:]
    merge = sorted_groups[:len(sorted_groups) - keep_count]
    new_groups = {}
    for i, (label, indices) in enumerate(keep):
        new_groups[f'k{i}'] = indices
    if merge:
        merged = []
        for label, indices in merge:
            merged.extend(indices)
        new_groups['catchall'] = merged
    return new_groups


def _get_member_names_at_level(df, indices, level):
    """Get normalized member names at a specific level for naming purposes."""
    names = []
    for i in indices:
        parts = split_path(df.loc[i, 'category_path'])
        if not parts:
            continue
        idx = min(level - 1, len(parts) - 1)
        names.append(normalize_and_lemmatize(parts[idx]))
    return names


def _name_group(df, indices, level, parent_name):
    """Generate a name for a group at a given level, avoiding parent word overlap."""
    member_names = _get_member_names_at_level(df, indices, level)
    if not member_names:
        return 'Category'
    name = name_cluster(member_names, level=level, parent_name=parent_name)
    # If name still overlaps with parent, remove parent words aggressively
    if parent_name and word_overlap(name, parent_name) > 0.2:
        name = remove_parent_words(name, parent_name)
        if not name or word_overlap(name, parent_name) > 0.2:
            # Try without parent constraint, then remove parent words
            name = name_cluster(member_names, level=level, parent_name='')
            name = remove_parent_words(name, parent_name)
            if not name or word_overlap(name, parent_name) > 0.2:
                # Last resort: use a generic descriptor
                name = f'Section {level}'
    return name


def _build_level_recursive(df, embeddings, indices, level, max_depth, parent_name, assignments):
    """Recursively build hierarchy levels.
    
    Args:
        df: full DataFrame
        embeddings: full embedding array
        indices: list of global row indices for this group
        level: current level (1-indexed)
        max_depth: maximum depth
        parent_name: name of the parent category
        assignments: dict of row_idx -> list of level names
    """
    if level > max_depth:
        return
    
    if len(indices) < 3:
        # Too few items to subdivide - fill remaining levels with empty
        for i in indices:
            while len(assignments[i]) < max_depth:
                assignments[i].append('')
        return
    
    # Get embeddings for this group
    group_embeddings = embeddings[indices]
    n_items = len(indices)
    
    # Determine target number of children (3-20)
    if n_items <= 5:
        target = max(3, n_items)
    elif n_items <= 15:
        target = n_items
    elif n_items <= 40:
        target = 10
    elif n_items <= 80:
        target = 15
    else:
        target = 20
    target = max(3, min(20, target))
    
    # Cluster
    labels = cluster_items(group_embeddings, target)
    groups = group_by_label(list(range(n_items)), labels)
    groups = enforce_child_count(groups, max_children=20, min_children=3)
    
    # Name each subgroup and assign
    for sub_label, sub_indices in groups.items():
        global_indices = [indices[idx] for idx in sub_indices]
        name = _name_group(df, global_indices, level, parent_name=parent_name)
        for i in global_indices:
            assignments[i].append(name)
        
        # Recurse to next level
        _build_level_recursive(
            df, embeddings, global_indices, level + 1, max_depth,
            parent_name=name, assignments=assignments
        )


def build_taxonomy(df, embeddings, max_depth=5):
    """Build the full 5-level unified taxonomy using recursive clustering.
    
    Args:
        df: DataFrame with columns: source, category_path, depth
        embeddings: numpy array of shape (n, d) - one embedding per row
        max_depth: maximum hierarchy depth (5)
    
    Returns:
        DataFrame with columns: source, category_path, depth, unified_level_1..5
    """
    n = len(df)
    assignments = {i: [] for i in range(n)}
    
    # Build the full recursive hierarchy starting from level 1
    all_indices = list(range(n))
    _build_level_recursive(
        df, embeddings, all_indices, level=1, max_depth=max_depth,
        parent_name='', assignments=assignments
    )
    
    # Pad assignments to max_depth
    for i in range(n):
        while len(assignments[i]) < max_depth:
            assignments[i].append('')
    
    # Build result DataFrame
    result = df[['source', 'category_path', 'depth']].copy()
    for level in range(1, max_depth + 1):
        col = f'unified_level_{level}'
        result[col] = [assignments[i][level - 1] for i in range(n)]
    
    return result
