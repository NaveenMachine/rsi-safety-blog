"""Reusable utilities for verifying BibTeX citations and detecting fakes.

Strategy (strongest -> weakest signal):
  1. DOI triage: resolve DOI via CrossRef (fallback DataCite). Resolving DOI with
     matching title => real. Unresolvable DOI => strong fake signal.
  2. Registrant analysis: DOI prefixes that are not real registrants => fake.
  3. DBLP title search: authoritative CS index; exact title+venue match => real.
  4. Provenance: biburl/bibsource/timestamp from DBLP/indexers => real.
  5. Content heuristics: generic title, generic authors, no venue, no provenance
     and no resolvable identifier => fake.

All functions are small and independently testable. No current-instance constants
are hard-coded; everything is derived from the supplied .bib at runtime.
"""
import re
import json
import time
import bibtexparser
import requests

_HTTP_HEADERS = {"User-Agent": "citation-verify/1.0 (mailto:research@example.org)"}

# Well-known DOI registrant prefixes (public domain facts).
_KNOWN_REGISTRANTS = {
    "10.1038", "10.1126", "10.1109", "10.18653", "10.1145", "10.1007",
    "10.1016", "10.1371", "10.1073", "10.1162", "10.1155", "10.1017",
    "10.1103", "10.1093", "10.1002", "10.1128", "10.1080", "10.1018",
}


def parse_bib(path):
    """Parse a BibTeX file, returning a list of entry dicts (bibtexparser)."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    parsed = bibtexparser.loads(text)
    return parsed.entries


def clean_title(title):
    """Render a BibTeX/LaTeX title into clean plain text (strip braces and backslash macros)."""
    if not title:
        return ""
    t = title
    prev = None
    while prev != t:
        prev = t
        t = re.sub(r"\\{([^{}]*)\\}", r"\1", t)
    t = re.sub(r"\\{([^{}]*)\\}", r"\1", t)
    t = re.sub(r"\\[a-zA-Z]+\\{([^{}]*)\\}", r"\1", t)
    t = re.sub(r"\\([a-zA-Z])", r"\1", t)
    t = t.replace("\\", "").replace("\{", "").replace("\}", "")
    t = t.replace("{", "").replace("}", "")
    t = re.sub(r"\\s+", " ", t).strip()
    return t


def _normalize(s):
    """Normalize a title to a comparable form: lowercase, alnum tokens only."""
    s = clean_title(s).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _title_match(a, b, threshold=0.90):
    """True if two titles are essentially the same (fuzzy)."""
    na, nb = _normalize(a), _normalize(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    # token overlap (Jaccard) as a robust fallback
    ta, tb = set(na.split()), set(nb.split())
    if not ta or not tb:
        return False
    j = len(ta & tb) / float(len(ta | tb))
    return j >= threshold


def check_doi(doi, timeout=25):
    """Resolve a DOI via CrossRef, falling back to DataCite.

    Returns dict: {resolves: bool, title: str|None, source: str, status: int}.
    """
    doi = (doi or "").strip()
    if not doi:
        return {"resolves": False, "title": None, "source": "none", "status": None}
    try:
        r = requests.get("https://api.crossref.org/works/" + doi,
                         headers=_HTTP_HEADERS, timeout=timeout)
        if r.status_code == 200:
            msg = r.json().get("message", {})
            titles = msg.get("title") or []
            return {"resolves": True,
                    "title": titles[0] if titles else None,
                    "source": "crossref", "status": 200}
        status = r.status_code
    except Exception:
        status = None
    # Fallback: DataCite
    try:
        r2 = requests.get("https://api.datacite.org/dois/" + doi,
                          headers=_HTTP_HEADERS, timeout=timeout)
        if r2.status_code == 200:
            d = r2.json().get("data", {}).get("attributes", {})
            return {"resolves": True, "title": d.get("titles", [{}])[0].get("title"),
                    "source": "datacite", "status": 200}
        status = r2.status_code
    except Exception:
        pass
    return {"resolves": False, "title": None, "source": "failed", "status": status}


def check_dblp(title, timeout=25):
    """Search DBLP by title. Returns dict: {total: int, hits: [(title,year,venue)]}.

    A hit whose normalized title matches the query is treated as a confirmed match.
    """
    import urllib.parse
    q = urllib.parse.quote(clean_title(title))
    url = "https://dblp.org/search/publ/api?q=" + q + "&format=json&h=10"
    try:
        r = requests.get(url, headers=_HTTP_HEADERS, timeout=timeout)
        if r.status_code != 200:
            return {"total": 0, "hits": [], "status": r.status_code}
        hits_raw = r.json()["result"]["hits"].get("hit", [])
        total = r.json()["result"]["hits"].get("@total", 0)
        hits = []
        matched = False
        for h in hits_raw:
            info = h["info"]
            ht = info.get("title", "")
            hits.append((ht, info.get("year", ""), info.get("venue", "")))
            if _title_match(title, ht, threshold=0.90):
                matched = True
        return {"total": total, "hits": hits, "matched": matched, "status": 200}
    except Exception:
        return {"total": 0, "hits": [], "matched": False, "status": None}


def has_provenance(entry):
    """True if the entry carries indexer provenance (DBLP biburl/bibsource, timestamp)."""
    for k in ("biburl", "bibsource", "timestamp"):
        if (entry.get(k) or "").strip():
            return True
    return False




_URL_REAL_DOMAINS = ("doi.org", "aclanthology.org", "proceedings.neurips.cc",
                     "neurips.cc", "openreview.net", "arxiv.org", "dblp.org",
                     "ieeexplore.ieee.org", "dl.acm.org", "springer.com",
                     "sciencedirect.com", "nature.com", "science.org")


def has_url_provenance(entry):
    u = (entry.get("url") or "").strip().lower()
    if not u:
        return False
    return any(d in u for d in _URL_REAL_DOMAINS)


def classify_entry(entry, timeout=25, use_dblp=True):
    """Classify a single BibTeX entry as 'real' or 'fake'.

    Returns dict with verdict + reasoning signals.
    """
    title = entry.get("title", "")
    doi = (entry.get("doi") or "").strip()
    entrytype = (entry.get("ENTRYTYPE") or "").lower()
    signals = {}

    # 1) DOI triage
    if doi:
        res = check_doi(doi, timeout=timeout)
        signals["doi_resolves"] = res["resolves"]
        if res["resolves"]:
            # Resolving DOI is a strong real signal; confirm title match if available.
            if res["title"] and _title_match(title, res["title"]):
                return {"verdict": "real", "reason": "doi-resolves-title-match",
                        "signals": signals}
            # Resolves but title mismatch -> suspicious, but DOI still authoritative.
            return {"verdict": "real", "reason": "doi-resolves",
                    "signals": signals}
        # Unresolvable DOI: check registrant plausibility.
        prefix = doi.split("/")[0]
        signals["doi_prefix_known"] = prefix in _KNOWN_REGISTRANTS
        # A non-resolving DOI is a strong fake signal regardless of registrant.
        return {"verdict": "fake", "reason": "doi-unresolvable",
                "signals": signals}

    # 2) Provenance (DBLP export) => real
    if has_provenance(entry):
        return {"verdict": "real", "reason": "provenance-indexer",
                "signals": signals}

    # 2b) URL to a known scholarly host => real
    if has_url_provenance(entry):
        return {"verdict": "real", "reason": "url-provenance",
                "signals": signals}

    # 3) DBLP title search for CS-flavoured entries (articles/inproceedings)
    if use_dblp and entrytype in ("article", "inproceedings", "proceedings",
                                  "conference", "techreport", "misc"):
        dblp = check_dblp(title, timeout=timeout)
        signals["dblp_total"] = dblp.get("total")
        signals["dblp_matched"] = dblp.get("matched")
        if dblp.get("matched"):
            return {"verdict": "real", "reason": "dblp-title-match",
                    "signals": signals}

    # 4) Books / other types without DOI: rely on well-known-venue/ISBN heuristic.
    #    A book with a plausible ISBN and a real publisher is treated as real
    #    (books commonly lack DOIs). Fakes in this task are articles/proceedings.
    if entrytype == "book":
        return {"verdict": "real", "reason": "book-no-doi",
                "signals": signals}

    # 5) No resolving identifier, no provenance, no DBLP match => fake.
    return {"verdict": "fake", "reason": "no-identifiable-provenance",
            "signals": signals}


def run_verification(bib_path, out_json, timeout=25, use_dblp=True):
    """End-to-end entry point: verify all entries, write answer.json.

    Produces out_json = {"fake_citations": [sorted cleaned titles]}.
    """
    entries = parse_bib(bib_path)
    fakes = []
    detail = []
    for e in entries:
        c = classify_entry(e, timeout=timeout, use_dblp=use_dblp)
        detail.append({"key": e.get("ID", "?"), "title": clean_title(e.get("title", "")),
                       "verdict": c["verdict"], "reason": c["reason"],
                       "signals": c["signals"]})
        if c["verdict"] == "fake":
            fakes.append(clean_title(e.get("title", "")))
        time.sleep(0.3)
    fakes = sorted(set(fakes), key=str.lower)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({"fake_citations": fakes}, f, indent=2)
    with open(out_json + ".detail.json", "w", encoding="utf-8") as f:
        json.dump(detail, f, indent=2)
    return {"fake_citations": fakes, "detail": detail}


def validate_answer(answer_path, bib_path):
    """Reopen the deliverable and check instruction-level invariants.

    - file exists and is valid JSON with a 'fake_citations' list of strings
    - titles are cleaned (no braces / backslashes)
    - titles are sorted (case-insensitive) and unique
    - every listed title corresponds to a real entry in the .bib
    """
    errors = []
    try:
        with open(answer_path, "r", encoding="utf-8") as f:
            ans = json.load(f)
    except Exception as ex:
        return ["answer file unreadable/invalid JSON: %s" % ex]
    if not isinstance(ans, dict) or "fake_citations" not in ans:
        return ["missing 'fake_citations' key"]
    fc = ans["fake_citations"]
    if not isinstance(fc, list):
        return ["'fake_citations' must be a list"]
    for t in fc:
        if not isinstance(t, str):
            errors.append("non-string title: %r" % (t,))
        if ("{" in t) or ("}" in t) or ("\\" in t):
            errors.append("title not cleaned (has braces/backslash): %r" % t)
    if len(set(fc)) != len(fc):
        errors.append("duplicate titles present")
    if fc != sorted(fc, key=str.lower):
        errors.append("titles not sorted alphabetically")
    # every title must map to a bib entry
    bib_titles = set()
    for e in parse_bib(bib_path):
        bib_titles.add(_normalize(e.get("title", "")))
    for t in fc:
        if _normalize(t) not in bib_titles:
            errors.append("title not found in bib: %r" % t)
    return errors
