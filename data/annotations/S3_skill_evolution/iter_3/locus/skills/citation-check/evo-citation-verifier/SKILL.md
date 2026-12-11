---
name: evo-citation-verifier
description: "Verify BibTeX bibliography integrity: detect fake/hallucinated citations. Use when a task asks to identify which references in a .bib file are fabricated, by combining DOI resolution (CrossRef/doi.org), DOI registrant analysis, DBLP/ACL provenance, and title/author heuristics. Produces a sorted, cleaned list of fake citation titles as JSON."
---

# Citation (BibTeX) Fake-Citation Verifier

Detects fabricated/hallucinated academic references in a BibTeX file and writes
the cleaned, alphabetically-sorted list of fake titles to a JSON file.

## When to use
- A task provides a `.bib` file (mix of real and fake citations) and asks which
  are fake/hallucinated, with output as a JSON `fake_citations` array of titles.

## Method (strongest -> weakest signal)
1. **Provenance**: entries carrying DBLP `biburl`/`bibsource` or an ACL Anthology
   URL/DOI are treated as genuine exports (real, indexed records).
2. **DOI resolution**: for entries with a DOI, query the CrossRef works API.
   A 200 (registered) DOI => genuine. A miss on a *known* publisher prefix is
   treated as ambiguous (coverage gap), NOT fake.
3. **DOI registrant analysis**: a DOI whose prefix is not a known registrant is
   a fabrication indicator (independent of resolution).
4. **DBLP title cross-check**: for no-DOI, no-provenance entries, search DBLP by
   title; a hit => genuine.
5. **Content heuristics**: generic/vague titles ("A Comprehensive Review", "
   Advances in X for Y", "Applications in X") and generic author names add
   suspicion. Heuristics alone never flag a citation that has a positive signal.

A citation is flagged **fake** only when it has a *negative* signal (unknown
registrant DOI, or no DOI + no provenance + no DBLP title match) AND no
*positive* signal, reinforced by a generic title.

## End-to-end usage (fresh agent)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-citation-verifier/scripts')
import utils

# Run on the supplied bibliography (paths are the only caller arguments).
fakes, report = utils.verify_bib('/root/test.bib', '/root/answer.json', online=True)
print('fake count:', len(fakes))
for r in report:
    print(('FAKE' if r['fake'] else 'real'), r['key'], '|', r['title'], '|', r['reasons'])

# Validate the deliverable against instruction-level invariants.
utils.validate_output('/root/answer.json')
print('validation ok')
```

`verify_bib(bib_path, out_path, online=True)` returns `(fake_titles, report)`
and writes `{"fake_citations": [...]}` to `out_path`. Set `online=False` to run
purely offline (uses registrant + provenance + heuristics only).
`validate_output(out_path)` reopens the file and asserts: key present, list of
strings, titles cleaned (no `{ }` or backslashes), stripped, sorted, unique.

## Helper functions (scripts/utils.py)
- `parse_bib(path)` -> list of `{entry_type, key, fields, raw}`
- `clean_title(t)` -> title with BibTeX/LaTeX formatting stripped
- `clean_author_list(a)` -> list of cleaned author names
- `generic_title_score(t)` -> 0..1 vagueness heuristic
- `known_registrants()`, `doi_prefix(doi)`, `doi_is_known_registrant(doi)`
- `crossref_lookup(doi)`, `doi_org_resolves(doi)`, `dblp_title_lookup(title)`
- `has_dblp_provenance(entry)`, `has_acl_provenance(entry)`, `get_doi(entry)`
- `assess_entry(entry, online)` -> `(is_fake, reasons)`
- `verify_bib(bib_path, out_path, online)` (end-to-end), `validate_output(out_path)`

## Notes
- Network calls fail-safe to `False` on any error, so the pipeline degrades to
  offline signals rather than crashing.
- No current-instance answers, titles, or IDs are hard-coded; all decisions are
  derived from the supplied entries plus live/public registry lookups.
