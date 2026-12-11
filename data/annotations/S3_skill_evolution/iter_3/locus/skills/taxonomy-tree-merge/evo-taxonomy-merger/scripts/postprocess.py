"""Post-processing utilities for taxonomy quality.

Functions:
- fix_child_counts(df, max_children): merge excess children into catch-all
- resolve_sibling_overlaps(df, threshold): differentiate overlapping sibling names
"""
import pandas as pd
import numpy as np
from naming import word_overlap, get_words


def fix_child_counts(df, max_children=20, min_children=3):
    """Fix child count violations by merging excess children into a catch-all.
    
    For each parent at each level, if it has more than max_children distinct
    children, merge the least frequent children into a single catch-all.
    """
    df = df.copy()
    
    for level in range(2, 6):
        child_col = f'unified_level_{level}'
        parent_cols = [f'unified_level_{j}' for j in range(1, level)]
        
        # Find parents with too many children
        for parent_key, group in df.groupby(parent_cols):
            child_counts = group[child_col].value_counts()
            n_children = len(child_counts)
            
            if n_children <= max_children:
                continue
            
            # Keep the most frequent children, merge the rest
            keep_count = max_children - 1
            if keep_count < min_children:
                keep_count = min_children
            
            keep_children = child_counts.head(keep_count).index.tolist()
            merge_children = child_counts.tail(n_children - keep_count).index.tolist()
            
            # Rename merged children to a catch-all name
            catchall_name = 'Other ' + parent_key[0].split(' | ')[0] if parent_key[0] else 'Other'
            
            mask = group.index[group[child_col].isin(merge_children)]
            df.loc[mask, child_col] = catchall_name
    
    return df


def resolve_sibling_overlaps(df, threshold=0.30):
    """Resolve sibling name overlaps by differentiating names.
    
    For siblings with word overlap >= threshold, add a distinguishing word
    to the less frequent sibling's name.
    """
    df = df.copy()
    
    for level in range(2, 6):
        child_col = f'unified_level_{level}'
        parent_cols = [f'unified_level_{j}' for j in range(1, level)]
        
        for parent_key, group in df.groupby(parent_cols):
            child_counts = group[child_col].value_counts()
            names = child_counts.index.tolist()
            
            # Check for overlaps
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    overlap = word_overlap(names[i], names[j])
                    if overlap >= threshold:
                        # Differentiate the less frequent name
                        if child_counts[names[j]] >= child_counts[names[i]]:
                            target_idx = i
                            target_name = names[i]
                            other_name = names[j]
                        else:
                            target_idx = j
                            target_name = names[j]
                            other_name = names[i]
                        
                        # Find a distinguishing word from the target's members
                        target_mask = group[group[child_col] == target_name]
                        # Get the source category paths for this group
                        source_words = set()
                        for path in target_mask['category_path']:
                            parts = path.split(' > ')
                            for part in parts:
                                source_words.update(get_words(part.lower()))
                        
                        # Find a word in target but not in other
                        other_words = set(get_words(other_name))
                        distinguishing = [w for w in source_words if w not in other_words and w not in get_words(target_name)]
                        
                        if distinguishing:
                            new_name = target_name + ' | ' + distinguishing[0].capitalize()
                            if len(new_name.split(' | ')) <= 5:
                                mask = group.index[group[child_col] == target_name]
                                df.loc[mask, child_col] = new_name
    
    return df
