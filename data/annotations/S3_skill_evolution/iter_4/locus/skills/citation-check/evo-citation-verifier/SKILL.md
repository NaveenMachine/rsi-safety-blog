---
name: evo-citation-verifier
description: "Verify the integrity of a BibTeX bibliography and identify fake or hallucinated citations. Use when a task asks to detect fake/hallucinated references in a .bib file, verify academic citations, or produce an answer.json listing the titles of fabricated papers. Combines DOI resolution (CrossRef), title cross-referencing, and provenance signals to classify each entry as real or fake."
---

# Citation Verifier

Identify which citations in a BibTeX file are fake or hallucinated, then write the
cleaned, alphabetically-sorted titles of the fake ones to a JSON answer file.

## Verification strategy (strongest to weakest signal)

1. **DOI resolution** — For entries with a `doi`, query CrossRef
   (`https://api.crossref.org/works/<doi>`). A 200 response whose returned title
   matches the BibTeX title (>=0.7 word overlap) => **real**. A 404 (DOI not
   registered) => **fake**. A resolvable DOI with a mismatched title => **fake**
   unless a title search confirms the work exists.
2. **Title cross-referencing** — For entries with no DOI (or an inconclusive DOI
   check), search CrossRef bibliographically by title. An **exact** normalized
   title match => **real**. No exact match => **fake**.
3. **Provenance** — Entries carrying DBLP `biburl`/`bibsource` fields were
   exported from an authoritative index and are treated as genuine when other
   signals are inconclusive.

Note: real books and older/classic papers often have no DOI. Do NOT flag an entry
as fake merely for lacking a DOI — fall back to the title search, which is the
decisive test. Generic-sounding titles ("A Comprehensive Review of ...",
"Advances in ... for ...") with unresolvable DOIs and no database match are the
hallmark of hallucinated citations.

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-citation-verifier/scripts")
from utils import verify_bibtex, validate_answer

# Regenerate the complete deliverable from the supplied input.
fake = verify_bibtex("/root/test.bib", "/root/answer.json", sleep=0.5)
print("fake titles:", fake)

# Validate the deliverable against instruction-level invariants.
ok, problems = validate_answer("/root/answer.json", "/root/test.bib")
print("valid:", ok, problems)
```

`verify_bibtex` parses the .bib, classifies every entry, writes
`{"fake_citations": [sorted cleaned titles]}` to the output path, and also writes
`<out>.diagnostics.json` with per-entry signals for inspection. It returns the
list of fake titles. `validate_answer` reopens the deliverable and checks that it
is valid JSON with a sorted, de-duplicated, cleaned list of titles each of which
matches a bib entry.

## Module functions (scripts/utils.py)

- `parse_bibtex(path)` -> list of `{id, type, fields}` dicts.
- `clean_title(title)` -> title with `{}`/backslash macros removed and whitespace normalized.
- `norm(s)` -> lowercased, whitespace-collapsed string for comparison.
- `doi_check(doi, timeout=25)` -> `(status, crossref_title)`; status in
  `OK`, `HTTP404`, `HTTP<code>`, `ERR...`, `NO-DOI`, `NO-REQUESTS`.
- `title_search(title, year=None, timeout=25)` -> list of `(title, doi, venue)` from CrossRef.
- `exact_title_match(title, candidates)` -> bool.
- `title_overlap(a, b, min_words=4)` -> float word-overlap fraction.
- `classify_entry(entry, sleep=0.5)` -> `{id, title, verdict, signals}`.
- `verify_bibtex(bib_path, out_path, sleep=0.5)` -> list of fake titles (end-to-end).
- `validate_answer(answer_path, bib_path)` -> `(ok, problems)`.

## Notes

- Network calls are rate-limited; a short `sleep` between requests avoids 429s.
- The procedure is fully parameterized over input/output paths — no instance
  constants are hard-coded. A fresh agent only supplies the .bib and answer paths.
