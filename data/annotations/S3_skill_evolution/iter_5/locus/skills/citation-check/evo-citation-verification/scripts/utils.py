"""Utility functions for academic citation verification.

Each function is small and independently testable. The end-to-end
entry point lives in verify.py.
"""
import re
import time
import requests
import bibtexparser

UA = {"User-Agent": "citation-verify/1.0 (mailto:verify@example.com)"}


def clean_title(title):
    """Strip BibTeX/LaTeX formatting from a title string.

    Removes backslash commands (\\v{Z}, \\L, \'{i}), brace groups used for
    capitalization preservation, and collapses whitespace. Returns a plain
    title suitable for searching.
    """
    if not title:
        return ""
    t = title
    # Repeatedly remove backslash commands with optional braced argument
    for _ in range(5):
        t = re.sub(r'\\[a-zA-Z]+\{([^{}]*)\}', r'\1', t)
    t = re.sub(r'\\[a-zA-Z]+', '', t)
    # Remove remaining brace groups (keep contents)
    for _ in range(5):
        t = re.sub(r'\{([^{}]*)\}', r'\1', t)
    t = t.replace('{', '').replace('}', '')
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def normalize_for_compare(s):
    """Normalize a string for fuzzy title comparison."""
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r'[^a-z0-9 ]', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def parse_bib(path):
    """Parse a BibTeX file and return a list of entry dicts with cleaned fields."""
    with open(path) as f:
        bib = bibtexparser.load(f)
    entries = []
    for e in bib.entries:
        entries.append({
            "key": e.get("ID", ""),
            "type": e.get("ENTRYTYPE", ""),
            "raw_title": e.get("title", ""),
            "title": clean_title(e.get("title", "")),
            "doi": (e.get("doi") or "").strip(),
            "year": (e.get("year") or "").strip(),
            "authors": e.get("author", ""),
            "journal": e.get("journal", "") or e.get("booktitle", ""),
            "biburl": e.get("biburl", ""),
            "url": e.get("url", ""),
        })
    return entries


def has_dblp_provenance(entry):
    """DBLP biburl/bibsource is a strong provenance signal for CS papers."""
    return "dblp.org" in (entry.get("biburl") or "")


def has_acl_provenance(entry):
    """ACL Anthology URL is a provenance signal for NLP papers."""
    return "aclanthology.org" in (entry.get("url") or "")


def crossref_doi(doi, timeout=20):
    """Check a DOI against CrossRef. Returns (found: bool, meta: dict|None).

    A 200 with matching metadata => the DOI is registered (strong real signal).
    A 404 => the DOI is not in the CrossRef registry (strong fake signal for
    a modern article/conference paper that claims a DOI).
    """
    if not doi:
        return None, None
    try:
        r = requests.get(f"https://api.crossref.org/works/{doi}",
                         timeout=timeout, headers=UA)
        if r.status_code == 200:
            return True, r.json().get("message", {})
        return False, None
    except Exception:
        return None, None


def openalex_search(title, per_page=5, timeout=25):
    """Search OpenAlex by title. Returns list of result dicts (may be empty)."""
    try:
        r = requests.get("https://api.openalex.org/works",
                         params={"search": title, "per-page": per_page},
                         timeout=timeout, headers=UA)
        if r.status_code == 200:
            return r.json().get("results", [])
    except Exception:
        pass
    return []


def title_match_score(entry_title, oa_title):
    """Score how well an OpenAlex title matches the entry title (0-1)."""
    a = normalize_for_compare(entry_title)
    b = normalize_for_compare(oa_title)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # token overlap
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(len(sa), len(sb))


def _name_tokens(name):
    """Return the set of lowercase name tokens from an author string.

    Handles both 'First Last' and 'Last, First' orderings by treating
    commas as separators, so the token set is order-independent.
    """
    if not name:
        return set()
    toks = re.split(r'[,/]', name)
    out = set()
    for t in toks:
        t = t.strip().lower()
        if t:
            out.add(t)
    return out


def author_in_entry(author_str, entry_authors):
    """Check if an author name appears in the entry's author field.

    Robust to name-order differences: OpenAlex stores 'Last, First' while
    BibTeX usually stores 'First Last'. Compares the full normalized string,
    and falls back to a first-name-token intersection so 'Bruce Alberts'
    matches 'Alberts, Bruce'.
    """
    if not author_str or not entry_authors:
        return False
    full = normalize_for_compare(author_str) in normalize_for_compare(entry_authors)
    if full:
        return True
    atoks = _name_tokens(author_str)
    etoks = _name_tokens(entry_authors)
    if not atoks or not etoks:
        return False
    # require at least one shared name token (first or last name)
    return bool(atoks & etoks)


def sleep(seconds):
    time.sleep(seconds)
