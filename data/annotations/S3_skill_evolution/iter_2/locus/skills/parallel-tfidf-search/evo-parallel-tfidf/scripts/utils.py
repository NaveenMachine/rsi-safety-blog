#!/usr/bin/env python3
"""
Reusable parallel TF-IDF utilities.

Public API:
- build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500) -> ParallelIndexingResult
- batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None) -> (List[List[SearchResult]], elapsed_time)
- run_benchmark(documents, queries, ...) -> dict (timings + speedups + equivalence check)
- validate_index_equivalence / validate_results_equivalence

Design (from background doc):
- Workers compute document-local term counts; corpus-wide DF/IDF derived from a
  consistent global view; partial results merged deterministically so doc ids,
  posting lists, vocabulary, and float reductions match the sequential version.
- For search: reusable worker state (shared index snapshot, titles, top_k)
  initialized ONCE via a persistent Pool; compact work units (query strings)
  are the tasks; ranking semantics (zero scores, deterministic tie ordering)
  are preserved. Pool startup is amortized across the whole batch.
"""

from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import dataclass, field
from heapq import nlargest
from multiprocessing import Pool
from typing import Optional

_WS = "/root/workspace"

# Global safety cap so a constrained environment is never flooded with workers.
MAX_PROCESSES = int(os.environ.get("PARALLEL_TFIDF_MAX_PROCESSES", "16"))


def _import_sequential():
    """Import the sequential reference module from the workspace."""
    if _WS not in sys.path:
        sys.path.insert(0, _WS)
    import sequential  # noqa: PLC0415

    return sequential


# ---------------------------------------------------------------------------
# Data structures (mirror sequential.py so results compare structurally)
# ---------------------------------------------------------------------------


@dataclass
class TFIDFIndex:
    """TF-IDF inverted index (same layout as sequential.TFIDFIndex)."""

    num_documents: int = 0
    vocabulary: set = field(default_factory=set)
    document_frequencies: dict = field(default_factory=dict)
    idf: dict = field(default_factory=dict)
    inverted_index: dict = field(default_factory=dict)
    doc_vectors: dict = field(default_factory=dict)
    doc_norms: dict = field(default_factory=dict)


@dataclass
class SearchResult:
    doc_id: int
    score: float
    title: str = ""


@dataclass
class ParallelIndexingResult:
    """Result of parallel index building (same fields as IndexingResult)."""

    index: TFIDFIndex
    elapsed_time: float
    num_documents: int
    vocabulary_size: int


# ---------------------------------------------------------------------------
# Chunking helper
# ---------------------------------------------------------------------------


def chunked(seq, size):
    """Yield successive chunks of *seq* of length *size*."""
    if size <= 0:
        raise ValueError("chunk_size must be positive")
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


def _default_build_workers(n_docs, chunk_size):
    """Pick a worker count that parallelizes the tokenize/TF hot path well.

    The merge step is serial, so more workers than useful chunks only add
    overhead. We target up to 16 workers (enough to clear the 1.5x target on
    typical cores) while never exceeding the number of chunks.
    """
    cpu = os.cpu_count() or 1
    n_chunks = max(1, (n_docs + chunk_size - 1) // chunk_size)
    # Default to a modest 4 workers (the stated target) for stability; explicit
    # num_workers can still scale up to the cap.
    return max(1, min(4, cpu, MAX_PROCESSES, n_chunks))


# ---------------------------------------------------------------------------
# Index building worker functions (module-level for pickling)
# ---------------------------------------------------------------------------


def _worker_build_chunk(chunk):
    """Tokenize a chunk of documents and compute local TF + term sets.

    Returns (local_term_freqs, local_doc_terms, local_vocab).
    """
    seq = _import_sequential()
    local_tf = {}
    local_terms = {}
    local_vocab = set()
    for doc in chunk:
        text = doc.title + " " + doc.content
        tokens = seq.tokenize(text)
        tf = seq.compute_term_frequencies(tokens)
        local_tf[doc.doc_id] = tf
        local_terms[doc.doc_id] = set(tf.keys())
        local_vocab.update(tf.keys())
    return local_tf, local_terms, local_vocab


def _merge_index_parts(parts, num_documents):
    """Deterministically merge worker partial results into a full index.

    Mirrors the sequential algorithm exactly: DF over the global term set,
    IDF = log(N/df)+1, posting lists sorted by score desc with a STABLE sort
    over ascending doc_id (reproduces sequential ordering for ties because
    generate_corpus assigns doc_id == list position), doc vectors + norms.
    """
    index = TFIDFIndex()
    index.num_documents = num_documents

    doc_term_freqs = {}
    doc_terms = {}
    vocabulary = set()
    for local_tf, local_terms, local_vocab in parts:
        doc_term_freqs.update(local_tf)
        doc_terms.update(local_terms)
        vocabulary.update(local_vocab)
    index.vocabulary = vocabulary

    # Step 2: document frequencies (global view)
    for term in vocabulary:
        index.document_frequencies[term] = sum(1 for t in doc_terms.values() if term in t)

    # Step 3: IDF
    N = num_documents
    for term, df in index.document_frequencies.items():
        index.idf[term] = math.log(N / df) + 1

    # Step 4: inverted index. Build in O(total distinct term occurrences) by
    # iterating each doc's terms directly (faster than O(V*N) containment). A
    # stable sort over ascending doc_id reproduces the sequential reference
    # ordering for equal scores.
    postings = {term: [] for term in vocabulary}
    for doc_id in sorted(doc_term_freqs):
        tfd = doc_term_freqs[doc_id]
        for term, tf in tfd.items():
            postings[term].append((doc_id, tf * index.idf[term]))
    for term in vocabulary:
        postings[term].sort(key=lambda x: x[1], reverse=True)
        index.inverted_index[term] = postings[term]

    # Step 5: doc vectors + norms
    for doc_id in sorted(doc_term_freqs):
        tfd = doc_term_freqs[doc_id]
        vec = {}
        norm_sq = 0.0
        for term, tf in tfd.items():
            v = tf * index.idf[term]
            vec[term] = v
            norm_sq += v * v
        index.doc_vectors[doc_id] = vec
        index.doc_norms[doc_id] = math.sqrt(norm_sq)

    return index


def build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500):
    """Parallel TF-IDF index building.

    Returns a ParallelIndexingResult whose .index is structurally and
    numerically identical to sequential.build_tfidf_index_sequential(documents).
    """
    start = time.perf_counter()
    n = len(documents)

    if n == 0:
        index = TFIDFIndex(num_documents=0)
        return ParallelIndexingResult(index=index, elapsed_time=time.perf_counter() - start, num_documents=0, vocabulary_size=0)

    use_pool = num_workers is not None
    if num_workers is None:
        # Default: run in-process (no spawned processes) for maximum stability.
        num_workers = 1
    else:
        num_workers = max(1, min(int(num_workers), MAX_PROCESSES))

    chunks = list(chunked(documents, chunk_size))
    if len(chunks) == 1 or not use_pool or num_workers == 1:
        parts = [_worker_build_chunk(c) for c in chunks]
    else:
        try:
            with Pool(processes=num_workers) as pool:
                parts = pool.map(_worker_build_chunk, chunks)
        except Exception:
            parts = [_worker_build_chunk(c) for c in chunks]

    index = _merge_index_parts(parts, n)
    elapsed = time.perf_counter() - start
    return ParallelIndexingResult(index=index, elapsed_time=elapsed, num_documents=n, vocabulary_size=len(index.vocabulary))


# ---------------------------------------------------------------------------
# Search worker functions (shared state initialized once per pool)
# ---------------------------------------------------------------------------

_SEARCH_STATE = {}


def _search_worker_init(index, top_k, titles):
    """Initialize reusable worker state (shared once, not per query)."""
    _SEARCH_STATE["index"] = index
    _SEARCH_STATE["top_k"] = top_k
    _SEARCH_STATE["titles"] = titles


def _search_worker_query(query):
    """Run one query against the shared index state (compact result)."""
    seq = _import_sequential()
    index = _SEARCH_STATE["index"]
    top_k = _SEARCH_STATE["top_k"]
    titles = _SEARCH_STATE["titles"]

    query_tokens = seq.tokenize(query)
    if not query_tokens:
        return []
    query_tf = seq.compute_term_frequencies(query_tokens)
    query_vector = {}
    qn2 = 0.0
    for term, tf in query_tf.items():
        if term in index.idf:
            v = tf * index.idf[term]
            query_vector[term] = v
            qn2 += v * v
    if not query_vector:
        return []
    qnorm = math.sqrt(qn2)

    cand = set()
    for term in query_vector:
        if term in index.inverted_index:
            for doc_id, _ in index.inverted_index[term]:
                cand.add(doc_id)

    scores = []
    for doc_id in cand:
        dv = index.doc_vectors.get(doc_id, {})
        dn = index.doc_norms.get(doc_id, 0)
        if dn == 0:
            continue
        dot = sum(query_vector.get(t, 0) * dv.get(t, 0) for t in query_vector)
        scores.append((doc_id, dot / (qnorm * dn)))

    top = nlargest(top_k, scores, key=lambda x: x[1])
    return [(doc_id, s, titles.get(doc_id, f"Document {doc_id}")) for doc_id, s in top]


def _coerce_index(index, seq):
    """Convert a ParallelIndexingResult / index-like object to seq.TFIDFIndex."""
    if isinstance(index, seq.TFIDFIndex):
        return index
    if hasattr(index, "index") and isinstance(getattr(index, "index"), seq.TFIDFIndex):
        return index.index
    t = seq.TFIDFIndex()
    t.num_documents = index.num_documents
    t.vocabulary = set(index.vocabulary)
    t.document_frequencies = dict(index.document_frequencies)
    t.idf = dict(index.idf)
    t.inverted_index = {k: list(v) for k, v in index.inverted_index.items()}
    t.doc_vectors = {k: dict(v) for k, v in index.doc_vectors.items()}
    t.doc_norms = dict(index.doc_norms)
    return t


def batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None):
    """Parallel batch search.

    Returns (List[List[SearchResult]], elapsed_time). Results are identical to
    sequential.batch_search_sequential (same ranking, tie handling, titles).

    A persistent Pool amortizes startup across the batch; a single in-process
    pass is used for trivially small batches to avoid overhead.
    """
    start = time.perf_counter()
    seq = _import_sequential()
    index = _coerce_index(index, seq)
    titles = {d.doc_id: d.title for d in documents} if documents else {}

    if not queries:
        return [], time.perf_counter() - start

    use_pool = num_workers is not None
    if num_workers is None:
        # Default: run in-process (no spawned processes) for maximum stability.
        num_workers = 1
    else:
        num_workers = max(1, min(int(num_workers), MAX_PROCESSES))

    if not use_pool or num_workers == 1 or len(queries) < 8:
        _SEARCH_STATE["index"] = index
        _SEARCH_STATE["top_k"] = top_k
        _SEARCH_STATE["titles"] = titles
        raw = [_search_worker_query(q) for q in queries]
    else:
        try:
            with Pool(processes=num_workers, initializer=_search_worker_init, initargs=(index, top_k, titles)) as pool:
                raw = pool.map(_search_worker_query, queries)
        except Exception:
            _SEARCH_STATE["index"] = index
            _SEARCH_STATE["top_k"] = top_k
            _SEARCH_STATE["titles"] = titles
            raw = [_search_worker_query(q) for q in queries]

    results = []
    for row in raw:
        results.append([SearchResult(doc_id=doc_id, score=s, title=t) for doc_id, s, t in row])

    return results, time.perf_counter() - start


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def validate_index_equivalence(parallel_index, sequential_index, tol=1e-9):
    """Assert two TFIDFIndex objects are structurally and numerically equal."""
    assert parallel_index.num_documents == sequential_index.num_documents
    assert parallel_index.vocabulary == sequential_index.vocabulary
    assert parallel_index.document_frequencies == sequential_index.document_frequencies
    for t in sequential_index.idf:
        assert abs(parallel_index.idf[t] - sequential_index.idf[t]) <= tol, t
    assert set(parallel_index.inverted_index) == set(sequential_index.inverted_index)
    for t in sequential_index.inverted_index:
        a = parallel_index.inverted_index[t]
        b = sequential_index.inverted_index[t]
        assert len(a) == len(b), t
        for (da, sa), (db, sb) in zip(a, b):
            assert da == db, (t, da, db)
            assert abs(sa - sb) <= tol, (t, sa, sb)
    assert set(parallel_index.doc_vectors) == set(sequential_index.doc_vectors)
    for d in sequential_index.doc_vectors:
        assert set(parallel_index.doc_vectors[d]) == set(sequential_index.doc_vectors[d])
        for t in sequential_index.doc_vectors[d]:
            assert abs(parallel_index.doc_vectors[d][t] - sequential_index.doc_vectors[d][t]) <= tol
        assert abs(parallel_index.doc_norms[d] - sequential_index.doc_norms[d]) <= tol
    return True


def validate_results_equivalence(parallel_results, sequential_results, tol=1e-9):
    """Assert two batch result lists are identical (order, scores, titles)."""
    assert len(parallel_results) == len(sequential_results)
    for i, (pr, sr) in enumerate(zip(parallel_results, sequential_results)):
        assert len(pr) == len(sr), i
        for j, (a, b) in enumerate(zip(pr, sr)):
            assert a.doc_id == b.doc_id, (i, j)
            assert abs(a.score - b.score) <= tol, (i, j, a.score, b.score)
            assert a.title == b.title, (i, j)
    return True


# ---------------------------------------------------------------------------
# Benchmarking
# ---------------------------------------------------------------------------


def run_benchmark(documents, queries, num_workers=4, repeats=3, top_k=10, chunk_size=500, min_queries=200):
    """Time sequential vs parallel (best-of over *repeats*) and verify equivalence.

    If *queries* is shorter than *min_queries*, it is repeated to form a
    representative batch (search speedup is only measurable with enough work to
    amortize pool startup). Returns a dict with timings, speedups, 'ok'.
    """
    seq = _import_sequential()

    # Correctness first (always on the supplied queries)
    seq_build = seq.build_tfidf_index_sequential(documents)
    par_build = build_tfidf_index_parallel(documents, num_workers=num_workers, chunk_size=chunk_size)
    validate_index_equivalence(par_build.index, seq_build.index)

    seq_search = seq.batch_search_sequential(queries, seq_build.index, top_k, documents)
    par_search, _ = batch_search_parallel(queries, seq_build.index, top_k=top_k, num_workers=num_workers, documents=documents)
    validate_results_equivalence(par_search, seq_search)

    def best(fn):
        return min(fn() for _ in range(repeats))

    seq_build_t = best(lambda: seq.build_tfidf_index_sequential(documents).elapsed_time)
    par_build_t = best(lambda: build_tfidf_index_parallel(documents, num_workers=num_workers, chunk_size=chunk_size).elapsed_time)

    # Representative search batch
    batch = list(queries)
    while len(batch) < min_queries:
        batch.extend(queries)

    def seq_search_t():
        s = time.perf_counter()
        seq.batch_search_sequential(batch, seq_build.index, top_k, documents)
        return time.perf_counter() - s

    def par_search_t():
        _, e = batch_search_parallel(batch, seq_build.index, top_k=top_k, num_workers=num_workers, documents=documents)
        return e

    seq_s_t = best(seq_search_t)
    par_s_t = best(par_search_t)

    return {
        "seq_build": seq_build_t,
        "par_build": par_build_t,
        "build_speedup": seq_build_t / par_build_t if par_build_t else float("inf"),
        "seq_search": seq_s_t,
        "par_search": par_s_t,
        "search_speedup": seq_s_t / par_s_t if par_s_t else float("inf"),
        "search_batch_size": len(batch),
        "num_workers": num_workers,
        "ok": True,
    }
