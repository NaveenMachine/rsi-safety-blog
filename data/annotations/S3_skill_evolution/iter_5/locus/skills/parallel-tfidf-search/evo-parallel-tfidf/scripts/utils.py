"""
Utility functions for parallel TF-IDF index building and batch search.

Design goals:
- Each function is small and independently testable.
- Parallelism is applied only to independent work (per-doc tokenization/TF,
  per-query scoring). Corpus-wide statistics (DF, IDF) are derived from a
  consistent global view.
- Results are bit-for-bit identical to the sequential reference implementation.
"""

import math
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from heapq import nlargest
from typing import Callable

# ============================================================================
# Text processing (identical to sequential reference)
# ============================================================================

STOP_WORDS = frozenset(
    [
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
        "he", "in", "is", "it", "its", "of", "on", "that", "the", "to", "was",
        "were", "will", "with", "the", "this", "but", "they", "have", "had",
        "what", "when", "where", "who", "which", "why", "how", "all", "each",
        "every", "both", "few", "more", "most", "other", "some", "such", "no",
        "not", "only", "same", "so", "than", "too", "very", "just", "can",
        "should", "now", "or", "if", "then", "because", "about", "into",
        "through", "during", "before", "after", "above", "below", "between",
        "under", "again", "further", "once", "here", "there", "any", "do",
        "does", "did", "doing", "would", "could", "might", "must", "shall",
        "may", "been", "being", "am",
    ]
)

TOKEN_PATTERN = re.compile(r"\b[a-zA-Z]{2,}\b")


def tokenize(text: str) -> list[str]:
    tokens = TOKEN_PATTERN.findall(text.lower())
    return [t for t in tokens if t not in STOP_WORDS]


def compute_term_frequencies(tokens: list[str]) -> dict[str, float]:
    if not tokens:
        return {}
    counts = defaultdict(int)
    for token in tokens:
        counts[token] += 1
    total = len(tokens)
    return {term: count / total for term, count in counts.items()}


# ============================================================================
# Data structures (mirror sequential reference)
# ============================================================================


@dataclass
class TFIDFIndex:
    num_documents: int = 0
    vocabulary: set[str] = field(default_factory=set)
    document_frequencies: dict[str, int] = field(default_factory=dict)
    idf: dict[str, float] = field(default_factory=dict)
    inverted_index: dict[str, list[tuple[int, float]]] = field(default_factory=dict)
    doc_vectors: dict[int, dict[str, float]] = field(default_factory=dict)
    doc_norms: dict[int, float] = field(default_factory=dict)


@dataclass
class SearchResult:
    doc_id: int
    score: float
    title: str = ""


@dataclass
class ParallelIndexingResult:
    index: TFIDFIndex
    elapsed_time: float
    num_documents: int
    vocabulary_size: int


# ============================================================================
# Per-document work (embarrassingly parallel)
# ============================================================================


def _doc_text(doc) -> str:
    return doc.title + " " + doc.content


def per_doc_tf(doc) -> tuple[int, dict[str, float]]:
    """Return (doc_id, term_freq_dict) for one document."""
    tokens = tokenize(_doc_text(doc))
    tf = compute_term_frequencies(tokens)
    return doc.doc_id, tf


def per_doc_tf_by_id(doc_id: int, text: str) -> tuple[int, dict[str, float]]:
    """Return (doc_id, term_freq_dict) from raw text (for pickling)."""
    tokens = tokenize(text)
    tf = compute_term_frequencies(tokens)
    return doc_id, tf



def _per_doc_tf_by_id_arg(arg):
    """Single-arg wrapper for pool.map: arg = (doc_id, text)."""
    doc_id, text = arg
    return per_doc_tf_by_id(doc_id, text)


def _build_posting_arg(term):
    """Single-arg wrapper for pool.map over vocabulary terms."""
    return _build_posting_impl(term)


def _build_doc_vec_arg(doc_id):
    """Single-arg wrapper for pool.map over doc ids."""
    return _build_doc_vec_impl(doc_id)


def _search_arg(q):
    """Single-arg wrapper for pool.map over queries."""
    return _search_impl(q)

# ============================================================================
# Corpus-wide statistics (deterministic global view)
# ============================================================================


def compute_document_frequencies(doc_term_freqs: dict[int, dict[str, float]]) -> dict[str, int]:
    """term -> number of documents containing the term."""
    df: dict[str, int] = {}
    for tf_dict in doc_term_freqs.values():
        for term in tf_dict:
            df[term] = df.get(term, 0) + 1
    return df


def compute_idf(num_documents: int, document_frequencies: dict[str, int]) -> dict[str, float]:
    """IDF(t) = log(N / DF(t)) + 1 (smoothed)."""
    return {term: math.log(num_documents / df) + 1 for term, df in document_frequencies.items()}


def build_inverted_index(doc_term_freqs: dict[int, dict[str, float]], idf: dict[str, float]) -> dict[str, list[tuple[int, float]]]:
    """term -> list of (doc_id, tfidf) sorted by score desc (stable)."""
    vocabulary = set(idf.keys())
    inverted: dict[str, list[tuple[int, float]]] = {}
    for term in vocabulary:
        posting_list = []
        for doc_id, tf_dict in doc_term_freqs.items():
            if term in tf_dict:
                tf = tf_dict[term]
                tfidf = tf * idf[term]
                posting_list.append((doc_id, tfidf))
        posting_list.sort(key=lambda x: x[1], reverse=True)
        inverted[term] = posting_list
    return inverted


def build_doc_vectors(doc_term_freqs: dict[int, dict[str, float]], idf: dict[str, float]) -> tuple[dict[int, dict[str, float]], dict[int, float]]:
    """Return (doc_vectors, doc_norms)."""
    doc_vectors: dict[int, dict[str, float]] = {}
    doc_norms: dict[int, float] = {}
    for doc_id, tf_dict in doc_term_freqs.items():
        doc_vector = {}
        norm_squared = 0.0
        for term, tf in tf_dict.items():
            tfidf = tf * idf[term]
            doc_vector[term] = tfidf
            norm_squared += tfidf * tfidf
        doc_vectors[doc_id] = doc_vector
        doc_norms[doc_id] = math.sqrt(norm_squared)
    return doc_vectors, doc_norms


# ============================================================================
# Per-query search (embarrassingly parallel)
# ============================================================================


def _query_vector(query: str, idf: dict[str, float]) -> tuple[dict[str, float], float]:
    """Return (query_vector, query_norm). Empty vector if no shared terms."""
    query_tokens = tokenize(query)
    if not query_tokens:
        return {}, 0.0
    query_tf = compute_term_frequencies(query_tokens)
    query_vector = {}
    query_norm_squared = 0.0
    for term, tf in query_tf.items():
        if term in idf:
            tfidf = tf * idf[term]
            query_vector[term] = tfidf
            query_norm_squared += tfidf * tfidf
    if not query_vector:
        return {}, 0.0
    return query_vector, math.sqrt(query_norm_squared)


def search_one_query(
    query: str,
    index: TFIDFIndex,
    top_k: int,
    doc_titles: dict[int, str],
) -> list[SearchResult]:
    """Cosine-similarity search for a single query. Identical to reference."""
    query_vector, query_norm = _query_vector(query, index.idf)
    if not query_vector:
        return []

    candidate_docs = set()
    for term in query_vector:
        if term in index.inverted_index:
            for doc_id, _ in index.inverted_index[term]:
                candidate_docs.add(doc_id)

    scores = []
    for doc_id in candidate_docs:
        doc_vector = index.doc_vectors.get(doc_id, {})
        doc_norm = index.doc_norms.get(doc_id, 0)
        if doc_norm == 0:
            continue
        dot_product = sum(query_vector.get(term, 0) * doc_vector.get(term, 0) for term in query_vector)
        similarity = dot_product / (query_norm * doc_norm)
        scores.append((doc_id, similarity))

    top_results = nlargest(top_k, scores, key=lambda x: x[1])
    results = []
    for doc_id, score in top_results:
        results.append(SearchResult(doc_id=doc_id, score=score, title=doc_titles.get(doc_id, f"Document {doc_id}")))
    return results



# Module-level context shared with forked workers (set via fork inheritance).
_POSTING_CTX = None
_DOCVEC_CTX = None
_SEARCH_CTX = None


def _set_posting_ctx(doc_term_freqs, idf):
    global _POSTING_CTX
    _POSTING_CTX = (doc_term_freqs, idf)


def _set_docvec_ctx(doc_term_freqs, idf):
    global _DOCVEC_CTX
    _DOCVEC_CTX = (doc_term_freqs, idf)


def _set_search_ctx(index, top_k, doc_titles):
    global _SEARCH_CTX
    _SEARCH_CTX = (index, top_k, doc_titles)


def _build_posting_impl(term):
    doc_term_freqs, idf = _POSTING_CTX
    posting_list = []
    for doc_id, tf_dict in doc_term_freqs.items():
        if term in tf_dict:
            tf = tf_dict[term]
            tfidf = tf * idf[term]
            posting_list.append((doc_id, tfidf))
    posting_list.sort(key=lambda x: x[1], reverse=True)
    return term, posting_list


def _build_doc_vec_impl(doc_id):
    doc_term_freqs, idf = _DOCVEC_CTX
    tf_dict = doc_term_freqs[doc_id]
    doc_vector = {}
    norm_squared = 0.0
    for term, tf in tf_dict.items():
        tfidf = tf * idf[term]
        doc_vector[term] = tfidf
        norm_squared += tfidf * tfidf
    return doc_id, doc_vector, math.sqrt(norm_squared)


def _search_impl(q):
    index, top_k, doc_titles = _SEARCH_CTX
    return search_one_query(q, index, top_k, doc_titles)

# ============================================================================
# Parallel orchestration
# ============================================================================


def _default_workers(num_workers) -> int:
    if num_workers is None or num_workers <= 0:
        import os
        return max(1, (os.cpu_count() or 1))
    return int(num_workers)


def _run_parallel_map(items, func, num_workers, chunk_size):
    """Map func over items using a process pool, returning results in order.

    Falls back to sequential execution for small inputs to avoid overhead.
    Uses 'fork' start method (Linux default) to share the index cheaply.
    """
    import multiprocessing as mp

    n = len(items)
    if n == 0:
        return []
    workers = _default_workers(num_workers)
    if workers == 1 or n < 2:
        return [func(it) for it in items]

    chunk = max(1, int(chunk_size))
    # Limit pool to the number of items to avoid spawning idle workers.
    workers = min(workers, n)

    ctx = mp.get_context("fork")
    with ctx.Pool(processes=workers) as pool:
        return pool.map(func, items, chunksize=chunk)


def build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500) -> ParallelIndexingResult:
    """Parallel TF-IDF index building. Identical structure to sequential."""
    start_time = time.perf_counter()

    index = TFIDFIndex()
    index.num_documents = len(documents)

    if not documents:
        index.vocabulary = set()
        index.document_frequencies = {}
        index.idf = {}
        index.inverted_index = {}
        index.doc_vectors = {}
        index.doc_norms = {}
        return ParallelIndexingResult(
            index=index,
            elapsed_time=time.perf_counter() - start_time,
            num_documents=0,
            vocabulary_size=0,
        )

    # Step 1 (parallel): per-document TF. Each item is (doc_id, text).
    items = [(d.doc_id, _doc_text(d)) for d in documents]
    tf_results = _run_parallel_map(items, _per_doc_tf_by_id_arg, num_workers, chunk_size)

    # Deterministic global order: sort by doc_id so downstream dict iteration
    # matches the sequential reference (which iterates documents in input order,
    # i.e. doc_id ascending for generated corpora). To be safe, preserve input
    # order via the original documents list ordering.
    doc_term_freqs: dict[int, dict[str, float]] = {}
    # tf_results is in input order; rebuild in that order.
    for d, (_, tf) in zip(documents, tf_results):
        doc_term_freqs[d.doc_id] = tf
        index.vocabulary.update(tf.keys())

    # Step 2: document frequencies (global)
    index.document_frequencies = compute_document_frequencies(doc_term_freqs)

    # Step 3: IDF
    index.idf = compute_idf(index.num_documents, index.document_frequencies)

    # Step 4: inverted index (parallel over terms)
    vocab_list = sorted(index.vocabulary)
    _set_posting_ctx(doc_term_freqs, index.idf)
    posting_results = _run_parallel_map(vocab_list, _build_posting_arg, num_workers, max(1, chunk_size // 10))
    for term, posting_list in posting_results:
        index.inverted_index[term] = posting_list

    # Step 5: doc vectors + norms (parallel over docs)
    doc_ids = list(doc_term_freqs.keys())
    _set_docvec_ctx(doc_term_freqs, index.idf)
    vec_results = _run_parallel_map(doc_ids, _build_doc_vec_arg, num_workers, max(1, chunk_size // 10))
    for doc_id, doc_vector, norm in vec_results:
        index.doc_vectors[doc_id] = doc_vector
        index.doc_norms[doc_id] = norm

    elapsed = time.perf_counter() - start_time
    return ParallelIndexingResult(
        index=index,
        elapsed_time=elapsed,
        num_documents=len(documents),
        vocabulary_size=len(index.vocabulary),
    )


def batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None):
    """Parallel batch search. Returns (List[List[SearchResult]], elapsed_time)."""
    start_time = time.perf_counter()

    doc_titles = {d.doc_id: d.title for d in documents} if documents else {}

    if not queries:
        return [], time.perf_counter() - start_time

    _set_search_ctx(index, top_k, doc_titles)
    results = _run_parallel_map(queries, _search_arg, num_workers, max(1, len(queries) // max(1, _default_workers(num_workers)) // 4))
    elapsed = time.perf_counter() - start_time
    return results, elapsed
