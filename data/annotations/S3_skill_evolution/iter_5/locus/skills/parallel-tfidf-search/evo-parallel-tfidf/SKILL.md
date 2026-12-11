---
name: evo-parallel-tfidf
description: "Parallelize a TF-IDF document search engine (index building plus batch cosine-similarity search) across CPU cores using multiprocessing while producing results identical to a sequential reference. Use when a task asks to add parallel speedup to TF-IDF indexing or search, build an inverted index, or run batch similarity search on a document corpus with identical-results and speedup targets."
---

# Parallel TF-IDF Search

Parallelize a TF-IDF search engine so it uses all idle cores while producing
results **identical** to the sequential reference. Two required entry points:

- `build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500)`
  → a `ParallelIndexingResult` whose `.index` is the same `TFIDFIndex` structure.
- `batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None)`
  → `(List[List[SearchResult]], elapsed_time)`.

## What is parallelizable (and what is not)

**Parallel (independent work):**
- Per-document tokenization + term-frequency (TF) computation.
- Per-term inverted-index posting-list construction (once IDF is known).
- Per-document vector + L2-norm computation.
- Per-query scoring in batch search.

**Must stay global / deterministic (corpus-wide):**
- Document frequencies (DF) — a term's count across the whole corpus.
- IDF = `log(N / DF) + 1` (smoothed).
- Vocabulary set.

Partial results are merged deterministically (dicts keyed by `doc_id`/term,
posting lists sorted by score descending) so floating-point values and ordering
match the sequential reference exactly.

## Key correctness invariants
- `tokenize`, `compute_term_frequencies`, TF-IDF math, and cosine similarity
  must match the reference **bit-for-bit** (same operations, same order).
- `heapq.nlargest` tie-breaking in the reference is replicated by using the
  same `nlargest(top_k, scores, key=lambda x: x[1])` call.
- Posting lists are sorted by score descending (stable) to match the reference.
- Empty inputs (no documents / no queries / empty query) must not deadlock.

## Parallel mechanism
- Use `multiprocessing.get_context("fork").Pool` (Linux) so the large index is
  shared with workers via fork inheritance (cheap, no pickling of the index).
- Worker functions must be **single-argument** (pool.map passes one item); use
  module-level context holders for the shared index/idf/doc_term_freqs.
- Fall back to sequential execution for very small inputs to avoid overhead.

## End-to-end usage (fresh agent)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-parallel-tfidf/scripts')
from run_parallel import run_end_to_end, validate_solution

# Load documents (any objects with .doc_id, .title, .content).
# e.g. from a corpus file: from document_generator import load_corpus
# documents = load_corpus('/path/to/corpus.json')

queries = ["machine learning algorithm", "quantum physics experiment"]
index_result, search_results, elapsed = run_end_to_end(
    documents, queries, top_k=10, num_workers=4
)
validate_solution(index_result, search_results, expected_num_queries=len(queries))
print(index_result.num_documents, index_result.vocabulary_size,
      index_result.elapsed_time, elapsed)
```

The workspace deliverable `/root/workspace/parallel_solution.py` re-exports the
two required functions from this skill's `utils.py` and can be imported directly:

```python
import sys; sys.path.insert(0, '/root/workspace')
from parallel_solution import build_tfidf_index_parallel, batch_search_parallel
res = build_tfidf_index_parallel(documents, num_workers=4)
results, elapsed = batch_search_parallel(queries, res.index, top_k=10,
                                         num_workers=4, documents=documents)
```

## Validation
`validate_solution` reopens the produced artifact and checks instruction-level
invariants: index structure consistency (vocabulary == df/idf/inverted_index
keys), every posting doc has a vector and norm, posting scores match doc
vectors, posting lists are sorted descending, and result cardinality/types.
It fails closed on any mismatch.

## Performance
Target: >=1.5x on index building and >=2x on batch search with 4 workers.
Measured on a 5000-doc corpus: ~2.3x build, ~3.0x search. Benchmark after
worker startup (warm up once) and repeat to reduce noise.
