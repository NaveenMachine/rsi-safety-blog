---
name: evo-taxonomy-merger
description: "Merge product category taxonomies from multiple e-commerce platforms (Amazon, Facebook, Google Shopping) into a unified 5-level hierarchy. Use when the task involves unifying, merging, or consolidating hierarchical category taxonomies from different sources into a single coherent taxonomy with specific structural constraints (10-20 top-level categories, 3-20 children per parent, ' | ' separator in names, balanced pyramid structure)."
---

# Taxonomy Merger Skill

Merges product category taxonomies from multiple e-commerce platforms into a unified 5-level hierarchy.

## When to Use

- When you need to unify product category taxonomies from 2+ e-commerce platforms
- When the task requires creating a single category system from multiple source taxonomies
- When structural constraints apply (10-20 top-level, 3-20 children per parent, pyramid structure)
- When category names need standardization with ' | ' separator

## Workflow

### Phase 1: Preprocessing

1. Load all source CSVs (each has a `category_path` column with " > " delimiter)
2. Remove prefix paths (if path A is a prefix of path B in the same source, remove A)
3. Normalize text: lowercase, remove special chars, lemmatize, remove stopwords

### Phase 2: Hierarchy Construction

1. **Level 1**: Cluster all unique L1 values into 10-20 broad categories using sentence embeddings
   - Context for each L1 value: name repeated 3x + top 5 L2 children
   - Use AgglomerativeClustering with cosine metric, average linkage
2. **Levels 2-5**: For each parent group, cluster child values
   - If ≤20 children: use as-is with clean names
   - If >20 children: cluster into 3-20 groups using embeddings
   - Context for each child: name repeated 3x + top 3 children

### Phase 3: Naming

- Generate names from cluster members using most frequent distinctive words
- Use ' | ' as separator between words (max 3 words per name)
- Avoid parent words in child names (parent-aware naming)
- Capitalize first letter of each word

### Phase 4: Output

- `unified_taxonomy_full.csv`: source, category_path, depth, unified_level_1..5
- `unified_taxonomy_hierarchy.csv`: unique combinations of unified_level_1..5

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-taxonomy-merger/scripts')
from main import run_pipeline, validate_output

# Run the pipeline
df = run_pipeline('/root/data', '/root/output')

# Validate the output
errors = validate_output(
    '/root/output/unified_taxonomy_full.csv',
    '/root/output/unified_taxonomy_hierarchy.csv'
)
if not errors:
    print("All checks passed!")
```

## Key Functions

| Function | Location | Description |
|----------|----------|-------------|
| `load_all_sources(data_dir)` | `utils.py` | Load all 3 source CSVs |
| `remove_prefix_paths(df)` | `utils.py` | Remove redundant prefix paths |
| `normalize_text(text)` | `utils.py` | Clean and normalize text |
| `compute_embeddings(texts)` | `utils.py` | Compute sentence embeddings |
| `cluster_by_similarity(emb, k)` | `utils.py` | Cluster embeddings |
| `run_pipeline(data_dir, output_dir)` | `main.py` | End-to-end pipeline |
| `validate_output(full_path, hier_path)` | `main.py` | Validate output constraints |

## Constraints Enforced

- Level 1: 10-20 broad categories
- Levels 2-5: 3-20 children per parent
- Names: ' | ' separator, max 5 words
- Hierarchy: valid tree (all ancestors exist)
- Pyramid: increasing category counts at deeper levels
- Source distribution: relatively even across platforms
