"""Utility functions for verifying academic BibTeX citations.

Each function is small and independently testable. The end-to-end entry
point is `verify_bibtex` and the validator is `validate_answer`.
"""
import re
import time
import json

try:
    import bibtexparser
except Exception:  # pragma: no cover
    bibtexparser = None

try:
    import requests
except Exception:  # pragma: no cover
    requests = None


# ---------------------------------------------------------------------------
# Parsing / cleaning
# ---------------------------------------------------------------------------
def parse_bibtex(path):
    """Parse a .bib file and return a list of entry dicts.

    Each dict has keys: 'id', 'type', 'fields' (raw field dict).
    """
    if bibtexparser is None:
        raise RuntimeError("bibtexparser is required to parse .bib files")
    with open(path, "r", encoding="utf-8") as f:
        bib = bibtexparser.load(f)
    entries = []
    for e in bib.entries:
        entries.append({
            "id": e.get("ID", ""),
            "type": e.get("ENTRYTYPE", ""),
            "fields": dict(e),
        })
    return entries


def clean_title(title):
    """Strip BibTeX formatting ({} and backslash macros) and normalize whitespace."""
    t = title or ""
    t = t.replace("{", "").replace("}", "")
    t = re.sub(r"\\[a-zA-Z]+\{?\}?", "", t)
    t = t.replace("\\", "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def norm(s):
    """Lowercase and collapse whitespace for comparison."""
    return re.sub(r"\s+", " ", s or "").strip().lower()


# ---------------------------------------------------------------------------
# Network verification (gracefully degrades when offline)
# ---------------------------------------------------------------------------
def _headers():
    return {"User-Agent": "citation-verifier/1.0 (mailto:check@example.com)"}


def doi_check(doi, timeout=25):
    """Check a DOI against CrossRef.

    Returns (status, crossref_title) where status is one of:
      'OK', 'HTTP404', 'HTTP<code>', 'ERR<...>', 'NO-REQUESTS'.
    """
    if not doi:
        return ("NO-DOI", "")
    if requests is None:
        return ("NO-REQUESTS", "")
    try:
        r = requests.get(
            "https://api.crossref.org/works/" + requests.utils.quote(doi),
            timeout=timeout, headers=_headers())
        if r.status_code == 200:
            ct = (r.json().get("message", {}).get("title") or [""])[0]
            return ("OK", ct)
        if r.status_code == 404:
            return ("HTTP404", "")
        return ("HTTP{}".format(r.status_code), "")
    except Exception as ex:
        return ("ERR{}".format(repr(ex)[:30]), "")


def title_search(title, year=None, timeout=25):
    """Search CrossRef bibliographically by title.

    Returns a list of (title, doi, venue) tuples (up to 3). Empty on error.
    """
    if requests is None:
        return []
    url = ("https://api.crossref.org/works?query.bibliographic="
           + requests.utils.quote(title) + "&rows=3")
    if year:
        url += "&filter=" + requests.utils.quote(
            "from-pub-date:{}-01-01,until-pub-date:{}-12-31".format(year, year))
    try:
        r = requests.get(url, timeout=timeout, headers=_headers())
        if r.status_code != 200:
            return []
        out = []
        for it in r.json().get("message", {}).get("items", [])[:3]:
            venue = (it.get("container-title") or [""])[0]
            out.append((it.get("title", [""])[0], it.get("DOI", ""), venue))
        return out
    except Exception:
        return []


def openalex_title_search(title, year=None, timeout=25):
    """Search OpenAlex by title. Returns list of display_name strings (up to 5).

    OpenAlex has broader book/venue coverage than CrossRef and is used as a
    fallback so a single source's gap cannot cause a false-positive fake flag.
    """
    if requests is None:
        return []
    url = ("https://api.openalex.org/works?search="
           + requests.utils.quote(title) + "&per-page=5")
    try:
        r = requests.get(url, timeout=timeout, headers=_headers())
        if r.status_code != 200:
            return []
        return [w.get("display_name", "")
                for w in r.json().get("results", [])[:5]]
    except Exception:
        return []


def exact_title_match(title, candidates):
    """Return True if any candidate title matches `title` exactly (normalized)."""
    t = norm(title)
    for c in candidates:
        ct = c[0] if isinstance(c, (list, tuple)) else c
        if norm(ct) == t:
            return True
    return False


def exact_match_anywhere(title, year=None, sleep=0.5):
    """Return True if `title` is found EXACTLY (normalized) in CrossRef or
    OpenAlex. This is the decisive real/fake test for DOI-less entries: a
    genuine paper/book will have an exact title record in at least one major
    index, while a hallucinated one will not."""
    cr = title_search(title, year)
    if exact_title_match(title, cr):
        return True
    time.sleep(sleep)
    oa = openalex_title_search(title, year)
    if exact_title_match(title, oa):
        return True
    return False


def title_overlap(bib_title, cand_title, min_words=4):
    """Fraction of significant (>min_words) words in bib_title found in cand_title."""
    words = [w for w in norm(bib_title).split() if len(w) > min_words]
    if not words:
        return 0.0
    ct = norm(cand_title)
    hits = sum(1 for w in words if w in ct)
    return hits / len(words)


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------
def classify_entry(entry, sleep=0.5):
    """Classify one parsed entry as 'real' or 'fake' using multi-signal logic.

    Signals (strongest to weakest):
      1. DOI present + resolves in CrossRef + title matches  -> REAL
      2. DOI present + resolves but title mismatches          -> suspect
      3. DOI present + 404 / unresolvable                     -> FAKE
      4. No DOI + exact title match in CrossRef               -> REAL
      5. No DOI + no exact match                              -> FAKE

    Returns dict with 'id', 'title', 'verdict', 'signals'.
    """
    fields = entry.get("fields", {})
    title = clean_title(fields.get("title", ""))
    doi = str(fields.get("doi", "")).strip().strip('"').strip("'")
    year = fields.get("year", "")
    year = int(year) if str(year).strip().isdigit() else None
    has_biburl = "biburl" in fields or "bibsource" in fields
    signals = {"doi": doi, "has_biburl": has_biburl}

    if doi:
        status, ct = doi_check(doi)
        signals["doi_status"] = status
        if status == "OK":
            frac = title_overlap(title, ct)
            signals["title_frac"] = round(frac, 2)
            if frac >= 0.7:
                return _result(entry, title, "real", signals)
            # resolvable but title mismatch -> check title search as tie-break
            cands = title_search(title, year)
            time.sleep(sleep)
            if exact_title_match(title, cands) or (cands and title_overlap(title, cands[0][0]) >= 0.8):
                return _result(entry, title, "real", signals)
            return _result(entry, title, "fake", signals)
        if status == "HTTP404":
            signals["note"] = "DOI not registered in CrossRef"
            return _result(entry, title, "fake", signals)
        # ERR / transient -> fall back to exact title search across indexes
        if exact_match_anywhere(title, year, sleep=sleep):
            return _result(entry, title, "real", signals)
        # inconclusive: lean on provenance
        signals["note"] = "DOI check inconclusive; using title/provenance"
        if has_biburl:
            return _result(entry, title, "real", signals)
        return _result(entry, title, "fake", signals)
    else:
        # No DOI: decisive test is an EXACT title record in a major index
        if exact_match_anywhere(title, year, sleep=sleep):
            signals["note"] = "no DOI but exact title found in index"
            return _result(entry, title, "real", signals)
        # strong provenance (DBLP export) suggests genuine even if not found
        if has_biburl:
            signals["note"] = "no DOI but DBLP provenance"
            return _result(entry, title, "real", signals)
        signals["note"] = "no DOI and no exact title match in any index"
        return _result(entry, title, "fake", signals)


def _result(entry, title, verdict, signals):
    return {
        "id": entry.get("id", ""),
        "title": title,
        "verdict": verdict,
        "signals": signals,
    }


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------
def verify_bibtex(bib_path, out_path, sleep=0.5):
    """Orchestrate: parse -> classify each entry -> write answer.json.

    Writes {"fake_citations": [sorted cleaned titles]} to out_path.
    Returns the list of fake titles.
    """
    entries = parse_bibtex(bib_path)
    results = [classify_entry(e, sleep=sleep) for e in entries]
    fake_titles = sorted({r["title"] for r in results if r["verdict"] == "fake"})
    payload = {"fake_citations": fake_titles}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # diagnostics
    diag = {"results": results}
    diag_path = out_path + ".diagnostics.json"
    with open(diag_path, "w", encoding="utf-8") as f:
        json.dump(diag, f, indent=2, ensure_ascii=False)
    return fake_titles


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------
def validate_answer(answer_path, bib_path):
    """Reopen the deliverable and check instruction-level invariants.

    Returns (ok, problems). Invariants:
      - file exists and is valid JSON
      - has key 'fake_citations' which is a list of strings
      - titles are cleaned (no stray '{', '}', or backslashes)
      - titles are sorted alphabetically
      - no duplicate titles
      - every listed title corresponds to a bib entry title
    """
    problems = []
    try:
        with open(answer_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as ex:
        return False, ["cannot read/parse answer: {}".format(ex)]
    if not isinstance(data, dict) or "fake_citations" not in data:
        return False, ["missing 'fake_citations' key"]
    fc = data["fake_citations"]
    if not isinstance(fc, list):
        return False, ["'fake_citations' is not a list"]
    for t in fc:
        if not isinstance(t, str):
            problems.append("non-string title: {!r}".format(t))
        else:
            if "{" in t or "}" in t or "\\" in t:
                problems.append("title not cleaned: {!r}".format(t))
    if fc != sorted(fc):
        problems.append("titles not sorted alphabetically")
    if len(fc) != len(set(fc)):
        problems.append("duplicate titles present")
    # every listed title must correspond to a bib entry
    bib_titles = {clean_title(e.get("fields", {}).get("title", ""))
                  for e in parse_bibtex(bib_path)}
    for t in fc:
        if isinstance(t, str) and t not in bib_titles:
            problems.append("title not in bib: {!r}".format(t))
    return (len(problems) == 0), problems
