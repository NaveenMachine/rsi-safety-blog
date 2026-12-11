---
name: evo-taxonomy-merger
description: "Merge multiple e-commerce product category taxonomies into a unified 5-level hierarchy. Use when the task involves combining Amazon, Facebook, and Google Shopping category CSVs into a single unified taxonomy with constraint enforcement (10-20 top categories, 3-20 children per parent, ' | ' name separator, parent-child non-overlap, sibling distinctiveness, balanced pyramid, cross-source distribution)."
---

# Taxonomy Merger Skill

Merges product category taxonomies from multiple e-commerce platforms into a unified 5-level hierarchy.

## End-to-End Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-taxonomy-merger/scripts')

from main import run_pipeline, validate_output

# Run the full pipeline
result = run_pipeline(data_dir='/root/data', output_dir='/root/output')

# Validate the output
errors, warnings = validate_output(output_dir='/root/output')
print(f"Errors: {len(errors)}, Warnings: {len(warnings)}")
for e in errors:
    print(f"  ERROR: {e}")
for w in warnings[:10]:
    print(f"  WARNING: {w}")
```

## Pipeline Phases

1. **Load sources**: Read amazon, facebook, google CSVs. Each has a `category_path` column with ` > ` delimiter.
2. **Preprocess**: Remove prefix paths (keep only leaf-level paths per source), normalize text (lowercase, remove special chars), lemmatize words.
3. **Embed**: Compute sentence embeddings using SentenceTransformer (all-MiniLM-L6-v2) on normalized paths.
4. **Build taxonomy**: Recursive hierarchical clustering. Level 1: cluster all items into 10-20 groups. Levels 2-5: recursively cluster within each parent group, targeting 3-20 children per parent.
5. **Post-process**: Fix child count violations (merge excess children into catch-all), resolve sibling name overlaps.
6. **Write output**: Two CSVs - full mapping (source, category_path, depth, unified_level_1..5) and hierarchy (unique level combinations).

## Module Reference

### preprocess.py
- `load_source(path, source_name)`: Load a CSV, return DataFrame with source and category_path
- `remove_prefix_paths_fast(paths)`: Keep only leaf-level paths
- `normalize_text(text)`: Lowercase, remove special chars, collapse spaces
- `lemmatize_word(word)`: Rule-based English lemmatizer
- `normalize_and_lemmatize(text)`: Full normalization pipeline
- `split_path(path)`: Split category_path into level names

### embedding.py
- `encode_texts(texts, batch_size, show_progress)`: Encode texts into normalized embeddings
- `get_model()`: Load and cache SentenceTransformer model

### naming.py
- `name_cluster(members, level, parent_name)`: Generate a name for a cluster
- `word_overlap(name_a, name_b)`: Jaccard word overlap
- `coverage_ratio(name, member_names)`: Fraction of members covered by name
- `check_sibling_overlap(names, threshold)`: Check sibling word overlap
- `remove_parent_words(name, parent_name)`: Remove parent words from name

### taxonomy_builder.py
- `build_taxonomy(df, embeddings, max_depth)`: Build full 5-level taxonomy
- `cluster_items(embeddings, n_clusters)`: Agglomerative clustering
- `enforce_child_count(groups, max_children, min_children)`: Merge excess children

### postprocess.py
- `fix_child_counts(df, max_children, min_children)`: Fix child count violations
- `resolve_sibling_overlaps(df, threshold)`: Differentiate overlapping sibling names

### main.py
- `run_pipeline(data_dir, output_dir)`: Full end-to-end pipeline
- `validate_output(output_dir)`: Validate output against task requirements

## Constraints Enforced

- Level 1: 10-20 broad categories
- Each level: 3-20 subcategories per parent
- Names: ` | ` separator, max 5 words, title case
- Parent-child: no word overlap (child name excludes parent words)
- Siblings: < 30% word overlap
- Balanced pyramid structure
- Cross-source distribution: all three sources represented

## Output Files

1. `unified_taxonomy_full.csv`: source, category_path, depth, unified_level_1..5
2. `unified_taxonomy_hierarchy.csv`: unified_level_1..5 (unique combinations)
