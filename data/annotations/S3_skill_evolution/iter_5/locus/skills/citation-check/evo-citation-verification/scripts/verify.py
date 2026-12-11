"""End-to-end entry point for citation verification.

Usage (fresh agent):
    import sys; sys.path.insert(0, '/app/environment/skills/evo-citation-verification/scripts')
    from verify import verify_bib, validate_answer
    result = verify_bib('/root/test.bib')
    validate_answer('/root/answer.json', '/root/test.bib')
"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (parse_bib, crossref_doi, openalex_search, title_match_score,
                   author_in_entry, has_dblp_provenance, has_acl_provenance, sleep)


def classify_entry(entry):
    """Classify a single parsed entry as 'real' or 'fake' using evidence.

    Returns (label, evidence_dict). Decision logic (strongest to weakest):
      1. DOI present + CrossRef FOUND  => real
      2. DOI present + CrossRef 404    => fake (unregistered DOI)
      3. DBLP or ACL Anthology provenance => real (indexer export)
      4. No DOI, no provenance: OpenAlex title+author match
         - strong match (>=0.85 title AND author present) => real
         - no match at all => fake
    """
    ev = {"key": entry["key"], "title": entry["title"], "signals": []}
    doi = entry["doi"]

    if doi:
        found, meta = crossref_doi(doi)
        if found is True:
            ev["signals"].append("crossref_doi_found")
            return "real", ev
        if found is False:
            ev["signals"].append("crossref_doi_404")
            return "fake", ev
        # network error -> fall through to other signals
        ev["signals"].append("crossref_error")

    if has_dblp_provenance(entry):
        ev["signals"].append("dblp_provenance")
        return "real", ev
    if has_acl_provenance(entry):
        ev["signals"].append("acl_provenance")
        return "real", ev

    # No DOI / no provenance: OpenAlex title+author search
    results = openalex_search(entry["title"])
    sleep(1.0)
    best = 0.0
    best_match = None
    for w in results:
        ts = title_match_score(entry["title"], w.get("display_name", ""))
        # author check: any of the entry's authors appears
        au_names = [a["author"]["display_name"] for a in w.get("authorships", [])]
        au_ok = any(author_in_entry(n, entry["authors"]) for n in au_names)
        if ts > best:
            best = ts
            best_match = (ts, au_ok, w.get("display_name", ""))

    if best >= 0.80 and best_match and best_match[1]:
        ev["signals"].append(f"openalex_match_{best:.2f}_author")
        return "real", ev
    if best >= 0.98:
        # near-exact title match: a real work with this exact title exists;
        # the claimed author likely just differs in name order/format.
        ev["signals"].append(f"openalex_exact_title_{best:.2f}")
        return "real", ev
    if best >= 0.80:
        # strong title match but no author overlap -> suspicious
        ev["signals"].append(f"openalex_title_only_{best:.2f}")
        return "fake", ev
    ev["signals"].append(f"openalex_nomatch_{best:.2f}")
    return "fake", ev


def verify_bib(bib_path):
    """Verify all entries in a BibTeX file. Returns dict with fake titles."""
    entries = parse_bib(bib_path)
    fakes = []
    report = []
    for e in entries:
        label, ev = classify_entry(e)
        report.append({"key": e["key"], "title": e["title"],
                       "label": label, "signals": ev["signals"]})
        if label == "fake":
            fakes.append(e["title"])
    fakes = sorted(set(fakes))
    return {"fake_citations": fakes, "report": report, "total": len(entries)}


def validate_answer(answer_path, bib_path):
    """Reopen the answer file and check instruction-level invariants.

    - valid JSON with 'fake_citations' list of strings
    - titles are cleaned (no backslash, no braces)
    - titles are sorted alphabetically
    - every title corresponds to a real entry in the bib
    Returns (ok: bool, messages: list).
    """
    msgs = []
    try:
        with open(answer_path) as f:
            data = json.load(f)
    except Exception as ex:
        return False, [f"cannot read answer: {ex}"]
    if "fake_citations" not in data or not isinstance(data["fake_citations"], list):
        return False, ["missing or invalid 'fake_citations' list"]
    fakes = data["fake_citations"]
    entries = parse_bib(bib_path)
    bib_titles = {e["title"] for e in entries}
    for t in fakes:
        if not isinstance(t, str):
            msgs.append(f"non-string title: {t!r}")
        if "\\" in t or "{" in t or "}" in t:
            msgs.append(f"title not cleaned: {t!r}")
        if t not in bib_titles:
            msgs.append(f"title not in bib: {t!r}")
    if fakes != sorted(fakes):
        msgs.append("titles not sorted alphabetically")
    if len(set(fakes)) != len(fakes):
        msgs.append("duplicate titles")
    return (len(msgs) == 0), msgs


if __name__ == "__main__":
    bib = sys.argv[1] if len(sys.argv) > 1 else "/root/test.bib"
    out = sys.argv[2] if len(sys.argv) > 2 else "/root/answer.json"
    res = verify_bib(bib)
    with open(out, "w") as f:
        json.dump({"fake_citations": res["fake_citations"]}, f, indent=2)
    print("Total:", res["total"])
    print("Fake:", res["fake_citations"])
    ok, msgs = validate_answer(out, bib)
    print("VALIDATION:", "OK" if ok else "FAIL", msgs)
