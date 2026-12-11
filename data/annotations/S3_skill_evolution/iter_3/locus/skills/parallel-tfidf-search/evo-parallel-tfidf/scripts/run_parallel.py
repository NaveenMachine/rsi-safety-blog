"""End-to-end entry point and validator for the parallel TF-IDF engine.

A fresh agent can regenerate the complete solution and validate it:

    import sys
    sys.path.insert(0, '/app/environment/skills/evo-parallel-tfidf/scripts')
    from run_parallel import build_solution, validate_solution
    build_solution('/root/workspace/parallel_solution.py')
    validate_solution('/root/workspace/parallel_solution.py')
"""

import importlib.util
import os
import sys
import time


def build_solution(output_path: str) -> str:
    """Write the parallel_solution.py deliverable that imports from this skill.

    The deliverable exposes the two required functions with the exact signatures
    from the task instruction, delegating to this skill's utils module.
    """
    skill_dir = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(out_dir, exist_ok=True)

    # Copy utils.py next to the deliverable so it is self-contained; the module
    # also falls back to the skill scripts directory if the local copy is absent.
    import shutil
    shutil.copyfile(os.path.join(skill_dir, 'utils.py'), os.path.join(out_dir, 'utils.py'))

    code = (
        'import os\n'
        'import sys\n'
        '\n'
        "_HERE = os.path.dirname(os.path.abspath(__file__))\n"
        f"_SKILL = {skill_dir!r}\n"
        '\n'
        'for _p in (_HERE, _SKILL):\n'
        "    if os.path.exists(os.path.join(_p, 'utils.py')) and _p not in sys.path:\n"
        '        sys.path.insert(0, _p)\n'
        '\n'
        'from utils import (  # noqa: E402\n'
        '    TFIDFIndex, SearchResult, IndexingResult, ParallelIndexingResult,\n'
        '    build_tfidf_index_parallel, batch_search_parallel,\n'
        ')\n'
        '\n'
        '__all__ = [\n'
        '    "TFIDFIndex", "SearchResult", "IndexingResult", "ParallelIndexingResult",\n'
        '    "build_tfidf_index_parallel", "batch_search_parallel",\n'
        ']\n'
    )
    with open(output_path, 'w') as f:
        f.write(code)
    return output_path


def _load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validate_solution(solution_path: str, num_docs: int = 500, num_queries: int = 50,
                      num_workers: int = 4, top_k: int = 10) -> dict:
    """Validate that the solution is identical to the sequential baseline and fast.

    Returns a dict with correctness booleans and measured speedups.
    Raises AssertionError if any correctness invariant fails.
    """
    sys.path.insert(0, '/root/workspace')
    from document_generator import generate_corpus
    from sequential import build_tfidf_index_sequential, batch_search_sequential

    sol = _load_module(solution_path, 'parallel_solution_under_test')

    docs = generate_corpus(num_docs, seed=42)

    # --- index correctness + speedup ---
    seq = build_tfidf_index_sequential(docs)
    par = sol.build_tfidf_index_parallel(docs, num_workers=num_workers)
    si, pi = seq.index, par.index
    assert si.num_documents == pi.num_documents
    assert si.vocabulary == pi.vocabulary
    assert si.document_frequencies == pi.document_frequencies
    assert si.idf == pi.idf
    assert si.doc_norms == pi.doc_norms
    assert si.doc_vectors == pi.doc_vectors
    for t in si.vocabulary:
        assert si.inverted_index[t] == pi.inverted_index[t], f'posting mismatch: {t}'
    index_ok = True
    build_speedup = seq.elapsed_time / par.elapsed_time

    # --- search correctness + speedup ---
    queries = [f'query term {i % 20} machine learning cloud security' for i in range(num_queries)]
    t0 = time.perf_counter()
    sres = batch_search_sequential(queries, si, top_k, docs)
    st = time.perf_counter() - t0
    pres, pt = sol.batch_search_parallel(queries, pi, top_k, num_workers=num_workers, documents=docs)
    assert len(sres) == len(pres)
    for i, (a, b) in enumerate(zip(sres, pres)):
        assert len(a) == len(b), f'result length mismatch query {i}'
        for ra, rb in zip(a, b):
            assert ra.doc_id == rb.doc_id and ra.score == rb.score and ra.title == rb.title, \
                f'result mismatch query {i}: {ra} vs {rb}'
    search_ok = True
    search_speedup = st / pt

    # --- edge cases ---
    er, ee = sol.batch_search_parallel([], pi, top_k, documents=docs)
    assert er == []
    eb = sol.build_tfidf_index_parallel([], num_workers=num_workers)
    assert eb.num_documents == 0 and eb.vocabulary_size == 0

    return {
        'index_identical': index_ok,
        'search_identical': search_ok,
        'build_speedup': build_speedup,
        'search_speedup': search_speedup,
        'build_meets_target': build_speedup >= 1.5,
        'search_meets_target': search_speedup >= 2.0,
    }


if __name__ == '__main__':
    out = build_solution('/root/workspace/parallel_solution.py')
    print('wrote', out)
    report = validate_solution(out)
    for k, v in report.items():
        print(f'{k}: {v}')
