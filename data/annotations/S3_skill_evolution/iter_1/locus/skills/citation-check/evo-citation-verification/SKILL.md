---
name: evo-citation-verification
description: "Detect fake / hallucinated academic citations in a BibTeX file. Use when a task asks to verify bibliography integrity, identify fabricated or hallucinated references, or flag which entries in a .bib file are not real. Produces a JSON list of cleaned, sorted fake-paper titles."
---

# Citation Verification (Fake / Hallucinated Reference Detection)

Given a BibTeX file, determine which entries are fake or hallucinated and write the
cleaned, alphabetically-sorted titles to an answer JSON file.

## Core method (strongest -> weakest signal)

1. **DOI triage** — For every entry with a `doi`, resolve it via the CrossRef works
   endpoint, falling back to DataCite. A *resolving* DOI is a strong **real** signal
   (confirm the returned title matches when present). An *unresolvable* DOI is a
   strong **fake** signal (the registrant prefix is often bogus too).
2. **Provenance** — Entries exported from an indexer carry `biburl` / `bibsource`
   (DBLP) or a `timestamp`. These are **real**.
3. **DBLP title search** — For `@article`/`@inproceedings` without a resolvable DOI,
   search DBLP by title. An exact/fuzzy title match in a real venue is **real**.
4. **Books** — Books commonly lack DOIs; a `@book` with a plausible ISBN/publisher is
   treated as **real** (fakes in these tasks are journal/conference papers).
5. **Residual** — No resolving identifier, no provenance, and no DBLP match => **fake**.

## Running it (fresh-agent example)

The end-to-end entry point parses the .bib, classifies every entry, writes the answer
file, and a validator re-checks the invariants. Only the input/output paths are
supplied; all detection logic lives in the skill.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-citation-verification/scripts')
from utils import run_verification, validate_answer

BIB = '/root/test.bib'
OUT = '/root/answer.json'

result = run_verification(BIB, OUT)          # writes OUT and OUT.detail.json
print('FAKES:', result['fake_citations'])

errors = validate_answer(OUT, BIB)
print('VALIDATION ERRORS:', errors)
assert not errors, errors
```

## Utility functions (scripts/utils.py)

- `parse_bib(path)` -> list of entry dicts.
- `clean_title(title)` -> strips `{}`, `\LaTeX` macros, collapses whitespace.
- `check_doi(doi, timeout)` -> `{resolves, title, source, status}` (CrossRef then DataCite).
- `check_dblp(title, timeout)` -> `{total, hits, matched, status}`.
- `has_provenance(entry)` -> bool (biburl/bibsource/timestamp).
- `classify_entry(entry, timeout, use_dblp)` -> `{verdict, reason, signals}`.
- `run_verification(bib_path, out_json, timeout, use_dblp)` -> end-to-end; writes
  `{"fake_citations": [...]}` plus a `.detail.json` sidecar.
- `validate_answer(answer_path, bib_path)` -> list of invariant violations (empty = ok).

## Notes / edge cases

- Titles in the answer must be **cleaned** (no `{}` or `\`) and **sorted**
  case-insensitively, with no duplicates.
- DOIs are case-insensitive; normalize before comparison.
- Network is required for DOI/DBLP checks. If a check errors, it is treated as
  "not resolved" (fail-closed for the DOI-real path, but a book with ISBN is still real).
- Never copy example values from background docs; derive everything from the supplied .bib.
