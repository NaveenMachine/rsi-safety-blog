#!/usr/bin/env python3
"""
End-to-end entry point for the parallel TF-IDF search engine.

This module exposes a thin orchestrator that a fresh agent can call to
regenerate the complete parallel solution from supplied inputs, plus a
validator that re-checks instruction-level invariants.

Usage (fresh agent):
    import sys
    sys.path.insert(0, '/app/environment/skills/evo-parallel-tfidf/scripts')
    from run_parallel import run_end_to_end, validate_solution
    # documents loaded from a corpus (see document_generator.load_corpus)
    result, search_results, elapsed = run_end_to_end(documents, queries, top_k=10, num_workers=4)
    validate_solution(result, search_results)
"""

import os
import sys
import time

# Ensure the skill's own utils are importable regardless of cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from utils import (  # noqa: E402
    build_tfidf_index_parallel,
    batch_search_parallel,
    TFIDFIndex,
    ParallelIndexingResult,
    SearchResult,
)


def run_end_to_end(documents, queries, top_k=10, num_workers=None):
    """Build the parallel index and run a parallel batch search.

    Args:
        documents: list of Document objects (any object with doc_id, title, content).
        queries: list of query strings.
        top_k: number of top results per query.
        num_workers: number of worker processes (None -> CPU count).

    Returns:
        (ParallelIndexingResult, List[List[SearchResult]], elapsed_search_time)
    """
    index_result = build_tfidf_index_parallel(documents, num_workers=num_workers)
    search_results, elapsed = batch_search_parallel(
        queries, index_result.index, top_k=top_k, num_workers=num_workers, documents=documents
    )
    return index_result, search_results, elapsed


def validate_solution(index_result, search_results, expected_num_queries=None):
    """Validate instruction-level invariants of the produced artifact.

    Checks:
      - index_result is a ParallelIndexingResult with a TFIDFIndex.
      - Index structure is internally consistent (vocabulary == df keys == idf keys
        == inverted_index keys; every posting doc_id has a vector and norm).
      - search_results has one list per query (if expected count given).
      - Every SearchResult has a non-negative-ish finite score and a doc_id.

    Returns True if all invariants hold, raises AssertionError otherwise.
    """
    assert isinstance(index_result, ParallelIndexingResult), "must be ParallelIndexingResult"
    idx = index_result.index
    assert isinstance(idx, TFIDFIndex), "index must be TFIDFIndex"

    vocab = idx.vocabulary
    assert set(idx.document_frequencies.keys()) == vocab, "df keys != vocabulary"
    assert set(idx.idf.keys()) == vocab, "idf keys != vocabulary"
    assert set(idx.inverted_index.keys()) == vocab, "inverted_index keys != vocabulary"

    for term, posting in idx.inverted_index.items():
        for doc_id, score in posting:
            assert doc_id in idx.doc_vectors, f"posting doc {doc_id} missing vector"
            assert doc_id in idx.doc_norms, f"posting doc {doc_id} missing norm"
            assert idx.doc_vectors[doc_id].get(term, 0) == score or abs(idx.doc_vectors[doc_id][term] - score) < 1e-12, \
                f"posting score mismatch for {term} doc {doc_id}"

    # posting lists must be sorted by score descending
    for term, posting in idx.inverted_index.items():
        scores = [s for _, s in posting]
        assert all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1)), f"posting not sorted desc: {term}"

    if expected_num_queries is not None:
        assert len(search_results) == expected_num_queries, "wrong number of query results"

    for qres in search_results:
        for r in qres:
            assert isinstance(r, SearchResult), "result must be SearchResult"
            assert isinstance(r.doc_id, int), "doc_id must be int"
            assert isinstance(r.score, float), "score must be float"
    return True


def main():
    """Standalone demo: generate a corpus, build index, run searches, validate."""
    # Import corpus generator from the workspace if available.
    try:
        sys.path.insert(0, '/root/workspace')
        from document_generator import generate_corpus
        docs = generate_corpus(2000, seed=42)
    except Exception:
        print("Could not generate corpus; run with a supplied corpus instead.")
        return

    queries = [
        "machine learning algorithm",
        "quantum physics experiment",
        "market revenue growth",
        "patient diagnosis treatment",
        "distributed systems scalability",
    ]
    index_result, search_results, elapsed = run_end_to_end(docs, queries, top_k=10, num_workers=4)
    validate_solution(index_result, search_results, expected_num_queries=len(queries))
    print(f"Index built: {index_result.num_documents} docs, vocab {index_result.vocabulary_size}, "
          f"build time {index_result.elapsed_time:.3f}s")
    print(f"Search elapsed: {elapsed:.3f}s, {len(search_results)} queries")
    for q, res in zip(queries, search_results):
        print(f"  '{q}': top {len(res)} -> {[(r.doc_id, round(r.score,4)) for r in res[:3]]}")


if __name__ == "__main__":
    main()
