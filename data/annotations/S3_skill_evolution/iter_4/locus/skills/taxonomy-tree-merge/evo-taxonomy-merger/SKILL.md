---
name: evo-taxonomy-merger
description: "Merge multiple e-commerce product category taxonomies (Amazon, Facebook, Google Shopping) into a unified 5-level hierarchy. Use when the task requires creating a unified category catalog from multiple platform CSV files with hierarchical category paths. Handles text normalization, lemmatization, embedding-based clustering, representative naming, and constraint validation (10-20 top categories, 3-20 children per parent, pipe-separated names max 5 words, 70%+ representativeness, balanced pyramid)."
---

# Taxonomy Merger

Merge multiple e-commerce product category taxonomies into a single unified 5-level hierarchy.

## When to Use

- Task requires unifying product categories from multiple e-commerce platforms
- Input is CSV files with `category_path` column using " > " as hierarchy delimiter
- Output is a unified 5-level taxonomy with specific structural constraints

## Workflow

### Step 1: Load and Preprocess

Load all source CSVs, split paths into level columns, remove prefix paths (keep only leaves).

### Step 2: Build Unified Taxonomy

1. **Level 1**: Embed all unique top-level names, cluster into 10-20 groups using agglomerative clustering (cosine distance, average linkage)
2. **Levels 2-5**: For each parent group, embed unique child names (batch per level for efficiency), cluster into 3-20 subgroups
3. **Naming**: Generate pipe-separated names (max 5 words) from member word frequencies, avoiding parent words

### Step 3: Write Outputs

- `unified_taxonomy_full.csv`: source, category_path, depth, unified_level_1..5
- `unified_taxonomy_hierarchy.csv`: unique combinations of unified_level_1..5

### Step 4: Validate

Check all constraints: top count 10-20, children 3-20, name length <=5 words, source distribution balanced.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-taxonomy-merger/scripts')
from utils import run_taxonomy_pipeline, validate_taxonomy

# Run the full pipeline
result = run_taxonomy_pipeline(
    input_dir='/root/data',
    output_dir='/root/output',
    model_name='all-MiniLM-L6-v2',
    n_top=15,
    max_children=20
)

print(f"Validation: {len(result['issues'])} issues")
for issue in result['issues']:
    print(f"  - {issue}")
```

## Key Functions

| Function | Purpose |
|----------|---------|
| `load_source_data(filepath, source)` | Load CSV, split into levels |
| `get_leaf_paths(df)` | Remove prefix paths, keep leaves |
| `compute_embeddings(texts, model)` | Sentence embeddings (batch) |
| `cluster_by_similarity(emb, n)` | Agglomerative clustering |
| `generate_category_name(members, parent)` | Pipe-separated name, max 5 words |
| `check_representativeness(name, members)` | Coverage check (>=70%) |
| `build_unified_taxonomy(df, model, n_top, max_children)` | Build 5-level hierarchy |
| `write_full_taxonomy(df, path)` | Write full mapping CSV |
| `write_hierarchy(df, path)` | Write hierarchy CSV |
| `validate_taxonomy(full, hier)` | Check all constraints |
| `run_taxonomy_pipeline(input, output, ...)` | End-to-end pipeline |

## Constraints Enforced

1. Top level: 10-20 broad categories
2. Each level: 3-20 subcategories per parent
3. Names: pipe-separated (" | "), max 5 words
4. Representativeness: 70%+ of members share a word with the name
5. Sibling distinctness: <30% word overlap
6. Balanced pyramid structure
7. Even source distribution across taxonomy

## Dependencies

- `sentence-transformers` (all-MiniLM-L6-v2)
- `scikit-learn` (AgglomerativeClustering)
- `nltk` (WordNetLemmatizer)
- `pandas`, `numpy`
