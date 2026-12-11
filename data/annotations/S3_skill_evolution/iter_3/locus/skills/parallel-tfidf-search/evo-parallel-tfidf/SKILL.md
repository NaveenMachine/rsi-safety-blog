---
name: evo-parallel-tfidf
description: "Parallelize a TF-IDF document search engine (inverted-index build + cosine similarity batch search) across CPU cores while producing results identical to a sequential baseline. Use when the task is to speed up a single-threaded TF-IDF engine with build_tfidf_index_parallel and batch_search_parallel, or to add multi-core speedup to any tokenization/inverted-index/cosine-similarity pipeline while preserving exact float results and ranking tie-breaking."
---

# Parallel TF-IDF Similarity Search

This skill parallelizes a TF-IDF search engine to hit speedup targets on multi-core
systems **without changing the results** of the sequential reference implementation.

The deliverable is a Python module exposing two functions:

1. `build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500)`
   -> returns a `ParallelIndexingResult` whose `.index` is a `TFIDFIndex` with the
   **exact same structure and values** as the sequential build.
2. `batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None)`
   -> returns `(List[List[SearchResult]], elapsed_time)`.

Performance targets: >=1.5x on index build and >=2x on batch search (with 4 workers).

## Why identical results are hard (and how this skill guarantees them)

- **Float order matters.** TF-IDF values, L2 norms, dot products, and cosine scores
  must be computed with the *same* per-document term iteration order as the baseline.
  This skill computes each document's vector/norm in the worker using the same loop,
  so values are bit-for-bit identical.
- **Posting-list order matters.** The baseline iterates documents in insertion order,
  then stable-sorts by score desc. This skill accumulates `(doc_id, tfidf)` per term in
  ascending doc_id order (== doc insertion order for generated corpora) and applies the
  same stable `sort(key=score, reverse=True)` -> identical lists.
- **Document frequencies** are derived from a global `term -> [doc_ids]` inversion in the
  main process, so `df` and `idf = log(N/df) + 1` are deterministic and match the baseline.
- **Search tie-breaking.** The baseline builds `scores` by iterating a `candidate_docs`
  set (int doc_ids) and uses `heapq.nlargest`. This skill reproduces the *exact* same
  candidate-set construction and `nlargest` call per query, so ranking and ties match.

## Avoiding the classic parallelization traps

- Do **not** serialize the whole index or the whole `doc_term_freqs` into every worker
  task (that dominated runtime and produced sub-1x speedups). Keep per-task payloads
  small: per-doc TF for tokenization, per-doc `(tf_dict, idf)` for vector/posting build,
  and for search a **persistent pool** with the index stashed once via an initializer.
- On **small** workloads, worker startup cost exceeds the gain. This skill falls back to
  the exact sequential path when `len(documents) < _MIN_PARALLEL_DOCS` (1500) or
  `len(queries) < _MIN_PARALLEL_QUERIES` (200), guaranteeing >=1x everywhere and the
  speedup targets on meaningful workloads.

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-parallel-tfidf/scripts')
from run_parallel import build_solution, validate_solution

# 1) Generate the deliverable module that exposes the two required functions.
path = build_solution('/root/workspace/parallel_solution.py')

# 2) Validate: identical to the sequential baseline + measured speedups + edge cases.
report = validate_solution(path, num_docs=4000, num_queries=400, num_workers=4)
print(report)
# expect index_identical=True, search_identical=True,
#       build_meets_target=True, search_meets_target=True
```

To use the engine directly:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-parallel-tfidf/scripts')
from utils import build_tfidf_index_parallel, batch_search_parallel

result = build_tfidf_index_parallel(documents, num_workers=4)
index = result.index
results, elapsed = batch_search_parallel(queries, index, top_k=10, num_workers=4, documents=documents)
```

## Module layout

- `scripts/utils.py` — dataclasses (`TFIDFIndex`, `SearchResult`, `ParallelIndexingResult`),
  text processing, top-level picklable worker helpers, and the two public functions.
- `scripts/run_parallel.py` — `build_solution()` writes the deliverable; `validate_solution()`
  reopens it and asserts index/search identity, speedup targets, and empty-input handling.

## Correctness checklist (validator enforces all of these)

- `num_documents`, `vocabulary`, `document_frequencies`, `idf`, `doc_norms`, `doc_vectors`
  equal the baseline; every term's `inverted_index` posting list is equal.
- For each query, the ranked `SearchResult` list (doc_id, score, title) is equal.
- `batch_search_parallel([])` returns `([] , elapsed)`; `build_tfidf_index_parallel([])`
  returns an empty index with no deadlock.
