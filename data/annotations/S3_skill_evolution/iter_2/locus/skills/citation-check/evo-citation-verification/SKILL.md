---
name: evo-citation-verification
description: "Detect fake/hallucinated citations in a BibTeX file. Use when a task asks to verify the integrity of a bibliography, identify fabricated or hallucinated references, and report their cleaned, sorted titles as JSON. Combines DOI resolution (CrossRef), DOI registrant analysis, indexer provenance (DBLP/ACL), and generic-metadata heuristics." 
---

# Citation Verification Skill

Detects fake or hallucinated academic citations in a BibTeX file and writes
the cleaned, alphabetically-sorted titles of the fakes to a JSON deliverable.

## Method (strongest to weakest signal)

1. **DOI resolution / CrossRef**: For entries with a DOI, query
   `https://api.crossref.org/works/<doi>`. A 200 (registered) with matching
   metadata is real; a 404 (unregistered) is the strongest fake signal.
2. **DOI registrant analysis**: A DOI whose registrant prefix (e.g. `10.5678`,
   `10.1234`) does not correspond to any known publisher is a fabrication
   indicator, independent of resolution.
3. **Provenance fields**: DBLP `biburl`/`bibsource`/`timestamp` or an ACL
   Anthology URL strongly suggest a genuine indexer export.
4. **No-DOI heuristic**: A modern article/proceeding with no DOI, no
   provenance, and a vague/generic title is treated as fake.

## End-to-end usage (fresh-agent example)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-citation-verification/scripts")
from utils import run_verification, validate_answer

BIB = "/root/test.bib"
OUT = "/root/answer.json"

fake = run_verification(BIB, OUT, use_network=True)
print("Fake citations:", fake)

ok, problems = validate_answer(OUT, BIB)
print("valid:", ok, problems)
```

## Utility functions (scripts/utils.py)

- `parse_bib(path)` -> list of `{key, entry_type, fields}` dicts
- `get_field(entry, name)` case-insensitive field lookup
- `has_doi(entry)` -> DOI string or None
- `clean_title(raw)` -> plain-text title (strips `{}` and `\\` macros)
- `registrant_known(doi)` -> True if prefix maps to a known publisher
- `provenance_signal(entry)` -> True if DBLP/ACL provenance present
- `crossref_lookup(doi)` -> `(status, metadata)`; status in found/notfound/error
- `classify_entry(entry, use_network=True)` -> `(label, reasons)`
- `run_verification(bib_path, out_path, use_network=True)` -> list of fake titles
- `validate_answer(answer_path, bib_path)` -> `(ok, problems)`

## Invariants enforced by the validator

- `fake_citations` is a list of strings, sorted alphabetically, no duplicates
- every reported title is cleaned (no `{`, `}`, or `\\`)
- every reported title matches a title present in the input BibTeX
