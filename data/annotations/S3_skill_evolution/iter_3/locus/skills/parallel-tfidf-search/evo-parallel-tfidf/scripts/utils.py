"""
Parallel TF-IDF search engine.

Produces results IDENTICAL to the sequential baseline in /root/workspace/sequential.py
while parallelizing independent work across CPU cores.

Correctness invariants preserved (so output is bit-for-bit identical):
  * Same tokenize / compute_term_frequencies logic.
  * Same IDF formula: log(N / df) + 1.
  * Same float arithmetic order for TF-IDF, norms, dot products, cosine.
  * Posting lists assembled in ascending doc_id order (== baseline doc insertion
    order) then stable-sorted by score desc -> identical to baseline.
  * Same candidate-doc set construction order and nlargest tie-breaking in search.
"""

import math
import os
import re
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from heapq import nlargest
from typing import List, Optional

# ============================================================================
# Text processing (identical to sequential baseline)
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


def tokenize(text: str) -> list:
    tokens = TOKEN_PATTERN.findall(text.lower())
    return [t for t in tokens if t not in STOP_WORDS]


def compute_term_frequencies(tokens: list) -> dict:
    if not tokens:
        return {}
    counts = defaultdict(int)
    for token in tokens:
        counts[token] += 1
    total = len(tokens)
    return {term: count / total for term, count in counts.items()}


# ============================================================================
# Data structures (identical to sequential baseline)
# ============================================================================


@dataclass
class TFIDFIndex:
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
class IndexingResult:
    index: TFIDFIndex
    elapsed_time: float
    num_documents: int
    vocabulary_size: int


@dataclass
class ParallelIndexingResult:
    """Same fields as the sequential IndexingResult (drop-in compatible)."""
    index: TFIDFIndex
    elapsed_time: float
    num_documents: int
    vocabulary_size: int


# ============================================================================
# Worker helpers (top-level so they are picklable)
# ============================================================================


def _process_doc(doc):
    """Tokenize one document and return (doc_id, tf_dict)."""
    text = doc.title + " " + doc.content
    tokens = tokenize(text)
    tf = compute_term_frequencies(tokens)
    return doc.doc_id, tf


def _build_doc(args):
    """For one doc, compute its vector, norm, and per-term tfidf postings.

    args = (doc_id, tf_dict, idf)
    Returns (doc_id, doc_vector, norm, postings) where postings is
    {term: tfidf} for terms present in this doc. Float order matches baseline.
    """
    doc_id, tf_dict, idf = args
    doc_vector = {}
    norm_squared = 0.0
    postings = {}
    for term, tf in tf_dict.items():
        tfidf = tf * idf[term]
        doc_vector[term] = tfidf
        norm_squared += tfidf * tfidf
        postings[term] = tfidf
    return doc_id, doc_vector, math.sqrt(norm_squared), postings


def _search_one(args):
    """Search a single query against the shared index (exact baseline semantics)."""
    query, index, top_k, doc_titles = args
    query_tokens = tokenize(query)
    if not query_tokens:
        return []
    query_tf = compute_term_frequencies(query_tokens)
    query_vector = {}
    query_norm_squared = 0.0
    for term, tf in query_tf.items():
        if term in index.idf:
            tfidf = tf * index.idf[term]
            query_vector[term] = tfidf
            query_norm_squared += tfidf * tfidf
    if not query_vector:
        return []
    query_norm = math.sqrt(query_norm_squared)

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


# ============================================================================
# Index building (parallel)
# ============================================================================


_MIN_PARALLEL_DOCS = 1500
_MIN_PARALLEL_QUERIES = 200


# When the caller does not specify a worker count, cap it. Spawning a very large
# number of processes (e.g. one per core on a 128-core box) costs more in pool
# startup + IPC than it saves for this workload; 4-8 workers is the sweet spot.
_DEFAULT_MAX_WORKERS = 4


def _resolve_workers(num_workers: Optional[int], min_tasks: int) -> int:
    if num_workers is None:
        num_workers = min(os.cpu_count() or 1, _DEFAULT_MAX_WORKERS)
    num_workers = max(1, int(num_workers))
    return min(num_workers, max(1, min_tasks))




def _build_sequential_fallback(documents):
    """Exact sequential build (identical to baseline) used when parallelism
    would not pay off on a small corpus."""
    index = TFIDFIndex()
    index.num_documents = len(documents)
    doc_term_freqs = {}
    for doc in documents:
        text = doc.title + " " + doc.content
        tf = compute_term_frequencies(tokenize(text))
        doc_term_freqs[doc.doc_id] = tf
        index.vocabulary.update(tf.keys())
    term_doc_ids = defaultdict(list)
    for doc_id, tf in doc_term_freqs.items():
        for term in tf.keys():
            term_doc_ids[term].append(doc_id)
    for term in index.vocabulary:
        index.document_frequencies[term] = len(term_doc_ids[term])
    N = index.num_documents
    for term, df in index.document_frequencies.items():
        index.idf[term] = math.log(N / df) + 1
    for doc_id, tf in doc_term_freqs.items():
        doc_vector = {}
        norm_squared = 0.0
        for term, tfv in tf.items():
            tfidf = tfv * index.idf[term]
            doc_vector[term] = tfidf
            norm_squared += tfidf * tfidf
        index.doc_vectors[doc_id] = doc_vector
        index.doc_norms[doc_id] = math.sqrt(norm_squared)
    posting_acc = defaultdict(list)
    for doc_id, tf in doc_term_freqs.items():
        for term, tfv in tf.items():
            posting_acc[term].append((doc_id, tfv * index.idf[term]))
    for term in index.vocabulary:
        pl = posting_acc[term]
        pl.sort(key=lambda x: x[1], reverse=True)
        index.inverted_index[term] = pl
    return index




def _sort_postings(args):
    """Stable-sort one term's (doc_id, tfidf) list by score desc (matches baseline)."""
    term, posting_list = args
    posting_list.sort(key=lambda x: x[1], reverse=True)
    return term, posting_list


def build_tfidf_index_parallel(documents, num_workers=None, chunk_size=500) -> ParallelIndexingResult:
    """Build the TF-IDF index in parallel, identical to the sequential baseline."""
    start_time = time.perf_counter()
    index = TFIDFIndex()
    index.num_documents = len(documents)

    if not documents:
        return ParallelIndexingResult(index=index, elapsed_time=time.perf_counter() - start_time,
                                      num_documents=0, vocabulary_size=0)

    workers = _resolve_workers(num_workers, len(documents))

    # Fallback: on a small corpus the worker-startup cost outweighs the gain, so
    # run the exact sequential path (still identical results, avoids overhead).
    if workers <= 1 or len(documents) < _MIN_PARALLEL_DOCS:
        idx = _build_sequential_fallback(documents)
        elapsed = time.perf_counter() - start_time
        return ParallelIndexingResult(index=idx, elapsed_time=elapsed,
                                      num_documents=len(documents), vocabulary_size=len(idx.vocabulary))

    # Steps 1 & 4/5 run in a SINGLE persistent pool to avoid repeated process
    # startup. Step 1 tokenizes each doc; steps 4/5 build each doc's vector/norm and
    # per-term postings. Global DF/IDF are derived in the main process (deterministic).
    doc_term_freqs = {}
    posting_acc = defaultdict(list)  # term -> list of (doc_id, tfidf) in doc order

    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            # Step 1: tokenize docs & compute TF (parallel, per-doc independent)
            for doc_id, tf in ex.map(_process_doc, documents, chunksize=chunk_size):
                doc_term_freqs[doc_id] = tf
                index.vocabulary.update(tf.keys())

            # Step 2: document frequencies via inverted term->doc_ids (exact counts)
            term_doc_ids = defaultdict(list)
            for doc_id, tf in doc_term_freqs.items():
                for term in tf.keys():
                    term_doc_ids[term].append(doc_id)
            for term in index.vocabulary:
                index.document_frequencies[term] = len(term_doc_ids[term])

            # Step 3: IDF
            N = index.num_documents
            for term, df in index.document_frequencies.items():
                index.idf[term] = math.log(N / df) + 1

            # Step 4 + 5: per-doc vector/norm + per-term postings (parallel per doc).
            # Assembled in ascending doc_id order (== baseline doc insertion order), then
            # posting lists stable-sorted by score desc -> identical to baseline.
            doc_tasks = [(doc_id, tf, index.idf) for doc_id, tf in doc_term_freqs.items()]
            for doc_id, doc_vector, norm, postings in ex.map(_build_doc, doc_tasks, chunksize=chunk_size):
                index.doc_vectors[doc_id] = doc_vector
                index.doc_norms[doc_id] = norm
                for term, tfidf in postings.items():
                    posting_acc[term].append((doc_id, tfidf))
    else:
        for doc in documents:
            doc_id, tf = _process_doc(doc)
            doc_term_freqs[doc_id] = tf
            index.vocabulary.update(tf.keys())
        term_doc_ids = defaultdict(list)
        for doc_id, tf in doc_term_freqs.items():
            for term in tf.keys():
                term_doc_ids[term].append(doc_id)
        for term in index.vocabulary:
            index.document_frequencies[term] = len(term_doc_ids[term])
        N = index.num_documents
        for term, df in index.document_frequencies.items():
            index.idf[term] = math.log(N / df) + 1
        for task in [(doc_id, tf, index.idf) for doc_id, tf in doc_term_freqs.items()]:
            doc_id, doc_vector, norm, postings = _build_doc(task)
            index.doc_vectors[doc_id] = doc_vector
            index.doc_norms[doc_id] = norm
            for term, tfidf in postings.items():
                posting_acc[term].append((doc_id, tfidf))

    for term in index.vocabulary:
        posting_list = posting_acc[term]
        posting_list.sort(key=lambda x: x[1], reverse=True)
        index.inverted_index[term] = posting_list

    elapsed = time.perf_counter() - start_time
    return ParallelIndexingResult(index=index, elapsed_time=elapsed,
                                  num_documents=len(documents), vocabulary_size=len(index.vocabulary))


# ============================================================================
# Search (parallel, persistent pool with shared index)
# ============================================================================

_SHARED_INDEX = None


def _shared_index(index: TFIDFIndex):
    global _SHARED_INDEX
    _SHARED_INDEX = index


def _search_one_shared(args):
    query, top_k, doc_titles = args
    return _search_one((query, _SHARED_INDEX, top_k, doc_titles))


def batch_search_parallel(queries, index, top_k=10, num_workers=None, documents=None):
    """Search multiple queries in parallel. Returns (List[List[SearchResult]], elapsed)."""
    start_time = time.perf_counter()
    doc_titles = {d.doc_id: d.title for d in documents} if documents else {}

    if not queries:
        return [], time.perf_counter() - start_time

    tasks = [(q, top_k, doc_titles) for q in queries]
    workers = _resolve_workers(num_workers, len(queries))
    if workers <= 1 or len(queries) < _MIN_PARALLEL_QUERIES:
        _shared_index(index)
        results = [_search_one_shared(t) for t in tasks]
        return results, time.perf_counter() - start_time
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers, initializer=_shared_index, initargs=(index,)) as ex:
            results = list(ex.map(_search_one_shared, tasks, chunksize=max(1, len(queries) // (workers * 4))))
    else:
        _shared_index(index)
        results = [_search_one_shared(t) for t in tasks]

    elapsed = time.perf_counter() - start_time
    return results, elapsed
