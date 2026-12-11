---
name: evo-parallel-tfidf
description: "Parallelize a sequential TF-IDF search engine (index build + batch cosine search) with multiprocessing while producing results identical to the sequential reference. Use when a task requires build_tfidf_index_parallel / batch_search_parallel with speedup targets and bit-identical output."
---

# Parallel TF-IDF Search

Parallelize a stdlib-only TF-IDF engine. The reference lives in
`/root/workspace/sequential.py` (functions `build_tfidf_index_sequential`,
`search_sequential`, `batch_search_sequential`, dataclasses `TFIDFIndex`,
`SearchResult`, `IndexingResult`). The deliverable is
`/root/workspace/parallel_solution.py` exposing:

- `build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500)` -> `ParallelIndexingResult` (with `.index` a `TFIDFIndex`-shaped object, plus `elapsed_time`, `num_documents`, `vocabulary_size`)
- `batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None)` -> `(List[List[SearchResult]], elapsed_time)`

Targets: >=1.5x speedup on index build, >=2x on search with 4 workers, and
results identical to sequential.

## Key algorithmic invariants (must preserve for identical output)

1. Tokenization/TF reuse the reference `tokenize` + `compute_term_frequencies`
   so floats are bit-identical.
2. DF is a GLOBAL count: `sum(1 for t in doc_terms.values() if term in t)`.
3. IDF = `log(N/df) + 1`.
4. Posting lists sorted by score DESC with a STABLE sort. The reference iterates
   documents in list order; because `doc_id == position` (generate_corpus uses
   `doc_id=i`), iterating `sorted(doc_term_freqs)` (by doc_id) reproduces that
   order, so ties resolve identically.
5. Search uses `nlargest(top_k, scores, key=score)` over a set of candidate
   docs; zero-norm docs are skipped; titles fall back to `f"Document {doc_id}"`.
6. Empty query / empty query-vector returns `[]`; empty corpus/queries handled
   without deadlock.

## How parallelism is applied

- **Build**: chunk documents by `chunk_size`; each worker tokenizes its chunk
  and returns local `(tf, term_sets, vocab)`. The parent merges deterministically
  (global DF/IDF, posting lists, vectors, norms). This parallelizes the dominant
  tokenize+TF cost.
- **Search**: a `Pool` with `initializer` shares the index + titles + top_k ONCE
  (reusable worker state outside the per-query hot path); each task is a compact
  query string. This parallelizes per-query scoring.

## Usage (end-to-end entry point + validator)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-parallel-tfidf/scripts")
from utils import (
    build_tfidf_index_parallel,
    batch_search_parallel,
    validate_index_equivalence,
    validate_results_equivalence,
    run_benchmark,
)

# Fresh-agent example: regenerate the deliverable and validate it.
sys.path.insert(0, "/root/workspace")
from document_generator import generate_corpus
corpus = generate_corpus(3000, seed=42)

# 1) Build in parallel and check equivalence against the sequential reference.
import sequential
seq_res = sequential.build_tfidf_index_sequential(corpus)
par_res = build_tfidf_index_parallel(corpus, num_workers=4, chunk_size=500)
validate_index_equivalence(par_res.index, seq_res.index)

# 2) Batch search in parallel and check equivalence.
queries = ["machine learning algorithm", "cloud security", "neural network training"]
seq_out = sequential.batch_search_sequential(queries, seq_res.index, 10, corpus)
par_out, _ = batch_search_parallel(queries, seq_res.index, top_k=10, num_workers=4, documents=corpus)
validate_results_equivalence(par_out, seq_out)

# 3) Benchmark (repeats, warm start) to confirm speedup targets.
report = run_benchmark(corpus, queries, num_workers=4, repeats=3)
print(report)
```

## Files

- `scripts/utils.py` — all parallel functions + validators + `run_benchmark`.
- `scripts/make_solution.py` — thin generator that writes
  `/root/workspace/parallel_solution.py` re-exporting the utils API (so the
  deliverable file is produced by the skill, not hand-written).

## Validation

`validate_index_equivalence` and `validate_results_equivalence` reopen the
produced structures and assert field-by-field equality (numeric tol 1e-9),
including posting-list order and titles. `run_benchmark` times sequential vs
parallel over `repeats` runs (best-of) and prints the speedups; it fails if
results diverge.
