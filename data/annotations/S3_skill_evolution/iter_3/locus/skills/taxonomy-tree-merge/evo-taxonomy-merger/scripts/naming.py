"""Naming utilities for taxonomy categories.

Functions:
- name_cluster(members, level, parent_name): generate a name for a cluster
- ensure_word_count(name, max_words): truncate to max words
- remove_parent_words(name, parent_name): remove words from parent name
- check_sibling_overlap(names, threshold): check word overlap between siblings
- word_overlap(name_a, name_b): Jaccard word overlap
- coverage_ratio(name, member_names): fraction of members covered by name
"""
import re
from collections import Counter


# Stop words to exclude from category names
_STOP_WORDS = {
    'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with',
    'by', 'from', 'is', 'are', 'was', 'were', 'be', 'been', 'it', 'its',
    'this', 'that', 'these', 'those', 'as', 'if', 'so', 'not', 'no',
    'yes', 'all', 'each', 'every', 'any', 'some', 'one', 'two', 'three',
    'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'the', 'a',
    'an', 's', 't', 'can', 'will', 'just', 'don', 'should', 'now',
    'also', 'into', 'over', 'under', 'between', 'through', 'during',
    'before', 'after', 'above', 'below', 'up', 'down', 'out', 'off',
    'again', 'further', 'then', 'once', 'here', 'there', 'when', 'where',
    'why', 'how', 'what', 'which', 'who', 'whom', 'whose', 'about',
    'against', 'while', 'per', 'via', 'etc', 'e', 'g', 'i', 'eg',
    'ie', 'vs', 'via', 'inc', 'ltd', 'co', 'corp', 'llc', 'plc',
}


def get_words(text):
    """Extract words from text (split by space and pipe)."""
    return re.findall(r'[a-z0-9]+', text.lower())


def word_overlap(name_a, name_b):
    """Compute Jaccard word overlap between two names."""
    words_a = set(get_words(name_a))
    words_b = set(get_words(name_b))
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union)


def coverage_ratio(name, member_names):
    """Compute what fraction of member_names contain at least one word from name."""
    name_words = set(get_words(name))
    if not name_words:
        return 0.0
    covered = 0
    for m in member_names:
        m_words = set(get_words(m))
        if name_words & m_words:
            covered += 1
    return covered / len(member_names) if member_names else 0.0


def name_cluster(members, level=1, parent_name=''):
    """Generate a name for a cluster of member category names.
    
    Uses ' | ' as separator between words. Max 5 words.
    Avoids words from parent name and stop words. Aims for 70%+ coverage.
    
    Args:
        members: list of normalized category name strings
        level: hierarchy level (1-5)
        parent_name: name of parent category (to avoid word overlap)
    
    Returns:
        A name string using ' | ' separator, max 5 words, title case
    """
    if not members:
        return 'Uncategorized'
    
    # Count word frequencies across all members, excluding stop words
    word_counts = Counter()
    for m in members:
        words = get_words(m)
        for w in words:
            if w not in _STOP_WORDS and len(w) > 1:
                word_counts[w] += 1
    
    # Remove parent words to avoid redundancy
    parent_words = set(get_words(parent_name)) if parent_name else set()
    
    # Select top words, excluding parent words and stop words
    candidate_words = []
    for word, count in word_counts.most_common(50):
        if word in parent_words:
            continue
        if word in _STOP_WORDS:
            continue
        if word in candidate_words:
            continue
        candidate_words.append(word)
    
    if not candidate_words:
        # Fallback: use most common non-stop word
        for word, count in word_counts.most_common(10):
            if word not in _STOP_WORDS:
                candidate_words.append(word)
                break
        if not candidate_words:
            candidate_words = ['Category']
    
    # Build name with ' | ' separator, max 5 words
    name_parts = candidate_words[:5]
    name = ' | '.join(w.capitalize() for w in name_parts)
    
    # Check coverage - if below 70%, use the single most common word
    if coverage_ratio(name, members) < 0.70 and len(candidate_words) > 1:
        name = candidate_words[0].capitalize()
    
    return name


def ensure_word_count(name, max_words=5):
    """Truncate name to max_words, preserving ' | ' separator structure."""
    parts = name.split(' | ')
    if len(parts) > max_words:
        parts = parts[:max_words]
    return ' | '.join(parts)


def remove_parent_words(name, parent_name):
    """Remove words from name that appear in parent_name."""
    parent_words = set(get_words(parent_name))
    name_parts = name.split(' | ')
    filtered = [w for w in name_parts if w.lower() not in parent_words]
    if not filtered:
        return name  # keep original if all words are in parent
    return ' | '.join(filtered)


def check_sibling_overlap(names, threshold=0.30):
    """Check if any pair of sibling names has word overlap >= threshold.
    
    Returns list of (i, j, overlap) tuples for violating pairs.
    """
    violations = []
    for i in range(len(names)):
        for j in range(i+1, len(names)):
            overlap = word_overlap(names[i], names[j])
            if overlap >= threshold:
                violations.append((i, j, overlap))
    return violations
