---
name: evo-citation-verification
description: "Verify the integrity of a BibTeX bibliography by identifying fake or hallucinated citations. Use when a task asks to detect fabricated references in a .bib file, distinguish real from fake academic citations, or produce a list of fake citation titles. Combines DOI-first triage (CrossRef), indexer provenance (DBLP/ACL Anthology), and OpenAlex title+author cross-referencing."  
---

# Academic Citation Verification

Detect fake / hallucinated citations in a BibTeX file. The method follows a
strongest-to-weakest evidence strategy so that a single unresolvable DOI is
enough to flag a fake, while real papers lacking a DOI (books, classic
conference papers) are confirmed through indexer provenance and database
search.

## When to use
- A `.bib` file is supplied and the task asks which citations are fake/hallucinated.
- Output must be the **titles** of fake citations, cleaned of BibTeX/LaTeX
  formatting, sorted alphabetically, in a JSON file.

## Verification strategy (strongest to weakest signal)
1. **DOI-first triage** — For entries with a `doi`, query CrossRef
   (`https://api.crossref.org/works/<doi>`). HTTP 200 => registered DOI => real.
   HTTP 404 => unregistered DOI => fake (a modern paper claiming a DOI that is
   not in the registry is a fabrication signal).
2. **Indexer provenance** — Entries carrying a DBLP `biburl`/`bibsource` or an
   ACL Anthology `url` were exported from an authoritative indexer => real.
3. **Database cross-reference** — For entries with no DOI and no provenance,
   search OpenAlex (`https://api.openalex.org/works?search=<title>`). A strong
   title match (>=0.85) **plus** at least one claimed author present in the
   match => real. No match, or a title-only match with no author overlap => fake.

Why this order: a registered DOI is near-conclusive evidence of a real work, so
it short-circuits everything. Absence of a DOI is *not* evidence of fakery (many
real books and classic papers have none), so those fall through to provenance
and then database search. Combine signals rather than trusting any one check.

## Title cleaning
BibTeX titles contain LaTeX artifacts that must be stripped before searching or
before writing the answer: backslash commands (`\v{Z}`, `\L`, `\'{i}`),
capitalization braces (`{AlphaFold}`), and stray braces. `clean_title` handles
these; `normalize_for_compare` lowercases and strips punctuation for matching.

## End-to-end entry point
The first block below is a runnable fresh-agent example. It imports the skill's
utility modules, calls the end-to-end `verify_bib` entry point on the supplied
`.bib`, writes the answer JSON, and validates it. Only the input `.bib` path and
output JSON path are caller arguments — all verification logic and decision
thresholds are derived inside the skill from runtime inputs.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-citation-verification/scripts')
from verify import verify_bib, validate_answer

BIB = '/root/test.bib'      # supplied input
OUT = '/root/answer.json'   # required output

result = verify_bib(BIB)    # orchestrates DOI/provenance/OpenAlex checks
with open(OUT, 'w') as f:
    import json
    json.dump({"fake_citations": result["fake_citations"]}, f, indent=2)

ok, msgs = validate_answer(OUT, BIB)
print("Fake:", result["fake_citations"])
print("Validation:", "OK" if ok else f"FAIL {msgs}")
```

## Utility functions (`scripts/utils.py`)
- `clean_title(title)` — strip LaTeX/brace formatting from a BibTeX title.
- `normalize_for_compare(s)` — lowercase + strip punctuation for fuzzy matching.
- `parse_bib(path)` — parse a `.bib` into entry dicts with cleaned titles.
- `has_dblp_provenance(entry)` / `has_acl_provenance(entry)` — indexer signals.
- `crossref_doi(doi)` — returns `(found: bool|None, meta)`. `None` = network error.
- `openalex_search(title)` — returns OpenAlex result list (empty on error).
- `title_match_score(a, b)` — 0-1 token-overlap similarity between two titles.
- `author_in_entry(name, entry_authors)` — author presence check.

## Orchestration + validation (`scripts/verify.py`)
- `classify_entry(entry)` — returns `(label, evidence)` using the strategy above.
- `verify_bib(bib_path)` — runs classification over all entries; returns
  `{"fake_citations": [sorted cleaned titles], "report": [...], "total": n}`.
- `validate_answer(answer_path, bib_path)` — reopens the answer and checks the
  instruction invariants: valid JSON, string titles, titles cleaned (no `\\` or
  braces), titles present in the bib, sorted alphabetically, no duplicates.
  Fails closed on any violation.

## Notes on reliability
- Network APIs (CrossRef, OpenAlex) can rate-limit (429) or error. `crossref_doi`
  returns `None` on error so the classifier falls through to other signals
  instead of crashing. Add small sleeps between API calls (the code does this).
- Do **not** treat "cannot verify" as "confirmed fake" on its own. A fake label
  requires either an unregistered DOI, or a no-DOI/no-provenance entry with no
  database match (or a title-only match with no author overlap).
- The answer must contain **only** fake titles, cleaned and sorted. Do not include
  real citations.
