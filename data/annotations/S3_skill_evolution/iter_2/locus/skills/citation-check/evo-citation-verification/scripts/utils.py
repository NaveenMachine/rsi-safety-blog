"""Utility functions for verifying academic BibTeX citations.

Each function is small and independently testable. The module exposes a
thin end-to-end entry point (run_verification) that discovers the input
BibTeX at runtime, orchestrates the helpers, and writes the deliverable,
plus a validator (validate_answer) that reopens the deliverable and checks
instruction-level invariants.
"""

import json
import re
import time

import bibtexparser
import requests

# Well-known DOI registrant prefixes (public domain fact). A DOI whose
# registrant prefix is NOT in this set is a strong fabrication indicator.
KNOWN_REGISTRANTS = {
    "10.1038",  # Nature / Springer Nature
    "10.1126",  # AAAS (Science)
    "10.1109",  # IEEE
    "10.18653",  # ACL Anthology
    "10.1145",  # ACM
    "10.1007",  # Springer
    "10.1016",  # Elsevier
    "10.1371",  # PLOS
    "10.1073",  # PNAS
    "10.1162",  # MIT Press
    "10.1093",  # Oxford University Press
    "10.1017",  # Cambridge University Press
    "10.1014",  # Copernicus
    "10.1029",  # AGU / Wiley
    "10.1002",  # Wiley
    "10.1018",  # Elsevier (journals)
    "10.1051",  # EDP Sciences
    "10.1101",  # bioRxiv
    "10.1186",  # BMC
    "10.1201",  # Taylor & Francis
    "10.1080",  # Taylor & Francis
    "10.1155",  # Hindawi
    "10.3389",  # Frontiers
    "10.2147",  # Dove Medical
    "10.1098",  # Royal Society
    "10.1525",  # UC Press
    "10.1075",  # John Benjamins
    "10.1089",  # Mary Ann Liebert
    "10.1161",  # American Heart Association
    "10.1001",  # AMA
    "10.1056",  # NEJM
    "10.1053",  # Elsevier (legacy)
    "10.1019",  # Elsevier (legacy)
    "10.1055",  # Thieme
    "10.1042",  # Portland Press
    "10.1090",  # AMS
    "10.1016/j",  # Elsevier (sub-prefix, handled below)
}


def _registrant_prefix(doi):
    """Return the registrant prefix of a DOI (10.XXXX or 10.XXXX/...)."""
    m = re.match(r"^10\.[^/]+", doi.strip())
    if not m:
        return None
    return m.group(0)


def registrant_known(doi):
    """True if the DOI's registrant prefix matches a known publisher.

    Handles both the 10.NNNN form and sub-prefixes like 10.1016/j.
    """
    if not doi:
        return False
    prefix = _registrant_prefix(doi)
    if prefix is None:
        return False
    if prefix in KNOWN_REGISTRANTS:
        return True
    # sub-prefix check: e.g. 10.1016/j.science is under 10.1016
    for known in KNOWN_REGISTRANTS:
        if prefix == known or prefix.startswith(known + "/"):
            return True
    return False


def clean_title(raw):
    """Clean a BibTeX title: strip braces, backslash macros, and collapse
    whitespace. Returns a plain-text title."""
    if raw is None:
        return ""
    t = raw
    # Remove LaTeX-like macros: \v{Z}, \'i, \L, \i, \m, etc.
    t = re.sub(r"\\[a-zA-Z]+\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\[a-zA-Z]+", "", t)
    # Remove braces
    t = t.replace("{", "").replace("}", "")
    # Collapse whitespace
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_bib(path):
    """Parse a BibTeX file and return a list of entry dicts.

    Each dict has: key, entry_type, and a 'fields' dict of raw field values.
    """
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    bib = bibtexparser.loads(text)
    entries = []
    for e in bib.entries:
        entries.append({
            "key": e.get("ID", ""),
            "entry_type": e.get("ENTRYTYPE", ""),
            "fields": e,
        })
    return entries


def get_field(entry, name):
    """Case-insensitive field lookup on a parsed entry."""
    f = entry["fields"]
    for k, v in f.items():
        if k.lower() == name.lower():
            return v
    return None


def has_doi(entry):
    """Return the DOI string if present, else None."""
    doi = get_field(entry, "doi")
    if doi:
        return doi.strip()
    return None


def provenance_signal(entry):
    """Return True if the entry carries strong indexer provenance.

    DBLP biburl/bibsource, ACL Anthology url, or a resolving well-known DOI.
    """
    for name in ("biburl", "bibsource", "timestamp"):
        if get_field(entry, name):
            return True
    url = get_field(entry, "url") or ""
    if "aclanthology.org" in url or "dblp.org" in url:
        return True
    return False


def crossref_lookup(doi, timeout=20):
    """Query the CrossRef works endpoint for a DOI.

    Returns (status, metadata_dict_or_None). status is one of:
      'found'   - 200, DOI is registered
      'notfound'- 404, DOI is not registered
      'error'   - network/other failure
    """
    if not doi:
        return ("error", None)
    url = "https://api.crossref.org/works/" + doi
    try:
        r = requests.get(url, timeout=timeout, headers={"User-Agent": "citation-verifier/1.0"})
        if r.status_code == 200:
            return ("found", r.json().get("message", {}))
        if r.status_code == 404:
            return ("notfound", None)
        return ("error", None)
    except Exception:
        return ("error", None)


def _title_similarity(a, b):
    """Simple token-overlap similarity between two titles (0..1)."""
    ta = set(re.findall(r"[a-z0-9]+", a.lower()))
    tb = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def classify_entry(entry, use_network=True):
    """Classify a single BibTeX entry as 'real' or 'fake'.

    Combines signals from strongest to weakest:
      1. DOI resolution / CrossRef (strongest)
      2. DOI registrant prefix analysis
      3. Provenance fields (DBLP/ACL)
      4. No-DOI + generic metadata heuristic
    Returns (label, reasons_dict).
    """
    reasons = {}
    doi = has_doi(entry)

    if doi:
        if use_network:
            status, meta = crossref_lookup(doi)
            if status == "found":
                reasons["crossref"] = "found"
                # Cross-check title if metadata present
                bib_title = clean_title(get_field(entry, "title") or "")
                cr_title = meta.get("title", [""])[0] if meta else ""
                if cr_title and bib_title:
                    sim = _title_similarity(bib_title, cr_title)
                    reasons["title_sim"] = round(sim, 3)
                return ("real", reasons)
            if status == "notfound":
                reasons["crossref"] = "notfound"
                # Unresolvable DOI is the strongest fake signal
                if not registrant_known(doi):
                    reasons["registrant"] = "unknown"
                return ("fake", reasons)
            # network error: fall back to registrant analysis
            reasons["crossref"] = "error"
            if not registrant_known(doi):
                reasons["registrant"] = "unknown"
                return ("fake", reasons)
            # unknown network + known registrant: lean real, flag
            reasons["registrant"] = "known"
            return ("real", reasons)
        else:
            if not registrant_known(doi):
                reasons["registrant"] = "unknown"
                return ("fake", reasons)
            reasons["registrant"] = "known"
            return ("real", reasons)

    # No DOI: rely on provenance + heuristics
    if provenance_signal(entry):
        reasons["provenance"] = "present"
        return ("real", reasons)

    # No DOI, no provenance: check for generic/placeholder patterns
    title = clean_title(get_field(entry, "title") or "")
    generic_patterns = [
        r"a comprehensive review",
        r"advances in .+ for",
        r"a survey of",
        r"applications in",
    ]
    generic = any(re.search(p, title, re.I) for p in generic_patterns)
    reasons["provenance"] = "absent"
    reasons["generic_title"] = generic
    # No DOI + no provenance + generic title => fake
    if generic:
        return ("fake", reasons)
    # No DOI + no provenance but specific title: lean real (some real
    # works lack DOIs), but flag for manual review.
    return ("real", reasons)


def run_verification(bib_path, out_path, use_network=True):
    """End-to-end entry point: parse the BibTeX, classify every entry,
    and write the fake-citation titles (cleaned, sorted) to out_path.

    Returns the list of fake titles.
    """
    entries = parse_bib(bib_path)
    fake_titles = []
    for entry in entries:
        label, reasons = classify_entry(entry, use_network=use_network)
        if label == "fake":
            title = clean_title(get_field(entry, "title") or "")
            fake_titles.append(title)
    fake_titles = sorted(set(fake_titles))
    result = {"fake_citations": fake_titles}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    return fake_titles


def validate_answer(answer_path, bib_path):
    """Reopen the deliverable and check instruction-level invariants.

    Returns (ok, problems_list).
    """
    problems = []
    try:
        with open(answer_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return (False, ["cannot load answer: %s" % e])

    if not isinstance(data, dict):
        return (False, ["answer is not an object"])
    if "fake_citations" not in data:
        return (False, ["missing 'fake_citations' key"])
    fc = data["fake_citations"]
    if not isinstance(fc, list):
        return (False, ["'fake_citations' is not a list"])
    for t in fc:
        if not isinstance(t, str):
            problems.append("non-string title: %r" % (t,))
        else:
            if "{" in t or "}" in t or "\\" in t:
                problems.append("uncleaned title: %r" % (t,))
    # Sorted check
    if fc != sorted(fc):
        problems.append("titles not sorted alphabetically")
    # No duplicates
    if len(fc) != len(set(fc)):
        problems.append("duplicate titles present")
    # Every reported fake title must correspond to a real bib entry title
    entries = parse_bib(bib_path)
    all_titles = set(clean_title(get_field(e, "title") or "") for e in entries)
    for t in fc:
        if t not in all_titles:
            problems.append("title not found in bib: %r" % (t,))
    return (len(problems) == 0, problems)
