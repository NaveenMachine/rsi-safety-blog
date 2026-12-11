"""Reusable helpers for academic citation (BibTeX) verification.

Small, independently testable functions. The end-to-end entry point
(verify_bib) is instance-agnostic: it discovers the bibliography at runtime
and decides fake vs real purely from the supplied entries plus live registry
lookups (CrossRef / doi.org) and public provenance signals (DBLP, ACL
Anthology). No current-instance answers are hard-coded.
"""
import re
import json
import urllib.request
import urllib.parse

try:
    import bibtexparser
    _HAS_BTP = True
except Exception:
    _HAS_BTP = False


def parse_bib(path):
    with open(path, 'r', encoding='utf-8') as fh:
        text = fh.read()
    if _HAS_BTP:
        return _btp_parse(text)
    return _regex_parse(text)


def _btp_parse(text):
    db = bibtexparser.loads(text)
    entries = []
    for e in db.entries:
        fields = {}
        for k, v in e.items():
            if k in ('ENTRYTYPE', 'ID'):
                continue
            fields[str(k).lower()] = _first(v)
        entries.append({
            'entry_type': str(e.get('ENTRYTYPE', '')).lower(),
            'key': str(e.get('ID', '')),
            'fields': fields,
            'raw': _block_for(text, e.get('ID', '')),
        })
    return entries


def _first(v):
    if isinstance(v, (list, tuple)):
        return v[0] if v else ''
    return v if v is not None else ''


def _block_for(text, key):
    pat = '@' + '[A-Za-z]+' + chr(92) + chr(123) + chr(92) + 's*' + re.escape(str(key)) + chr(92) + 'b'
    m = re.search(pat, text)
    if not m:
        return ''
    start = m.start()
    depth = 0
    for i in range(m.end() - 1, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return text[start:]


def _regex_parse(text):
    entries = []
    header = '@' + '([A-Za-z]+)' + chr(92) + chr(123) + '([^,]+),' 
    for m in re.finditer(header, text):
        etype = m.group(1).lower()
        key = m.group(2).strip()
        start = m.start()
        depth = 0
        end = len(text)
        for i in range(m.end() - 1, len(text)):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        body = text[m.end():end - 1]
        fields = {}
        fpat = '(' + chr(92) + 'w+)' + chr(92) + 's*=' + chr(92) + 's*(' + chr(92) + chr(123) + '.*?' + chr(92) + chr(125) + '|' + chr(34) + '.*?' + chr(34) + '|[^,' + chr(92) + 'n]+)'
        for fm in re.finditer(fpat, body, re.S):
            fields[fm.group(1).lower()] = _strip_delims(fm.group(2))
        entries.append({'entry_type': etype, 'key': key, 'fields': fields,
                        'raw': text[start:end]})
    return entries


def _strip_delims(s):
    s = s.strip()
    if s.startswith('{') and s.endswith('}'):
        return s[1:-1]
    if s.startswith(chr(34)) and s.endswith(chr(34)):
        return s[1:-1]
    return s


def clean_title(t):
    if t is None:
        return ''
    s = str(t)
    s = s.replace(chr(92) + '{', '').replace(chr(92) + '}', '')
    s = re.sub(chr(92) + chr(92) + '[A-Za-z]+' + chr(92) + chr(123) + '([^{}]*)' + chr(92) + chr(125), chr(92) + '1', s)
    s = re.sub(chr(92) + chr(92) + '[A-Za-z]+', '', s)
    s = s.replace('{', '').replace('}', '').replace(chr(92), '')
    s = re.sub(chr(92) + 's+', ' ', s).strip()
    return s


def clean_author_list(a):
    if not a:
        return []
    parts = re.split(chr(92) + 's+and' + chr(92) + 's+', str(a))
    out = []
    for p in parts:
        p = p.strip()
        p = re.sub(chr(92) + chr(92) + '[A-Za-z]+' + chr(92) + chr(123) + '([^{}]*)' + chr(92) + chr(125), chr(92) + '1', p)
        p = re.sub(chr(92) + chr(92) + '[A-Za-z]+', '', p)
        p = p.replace('{', '').replace('}', '').strip()
        if p and p.lower() != 'others':
            out.append(p)
    return out


def generic_title_score(title):
    t = re.sub('[^a-z0-9 ]', ' ', (title or '').lower())
    t = re.sub(chr(92) + 's+', ' ', t).strip()
    patterns = [
        'a comprehensive review',
        'comprehensive review of',
        'advances in',
        'applications in',
        'a survey of',
        'recent advances',
        '^review of',
        'in deep learning',
    ]
    hits = sum(1 for p in patterns if re.search(p, t))
    if len(t.split()) <= 6:
        hits += 0.5
    return min(1.0, hits / 2.0)


def known_registrants():
    return {
        '10.1038', '10.1126', '10.1109', '10.18653', '10.1145', '10.1007',
        '10.1016', '10.1371', '10.1073', '10.1162', '10.1093', '10.1017',
        '10.1186', '10.3389', '10.5555', '10.1865', '10.48550', '10.1140',
        '10.1002', '10.1098', '10.1155', '10.1089', '10.1080', '10.1177',
    }


def doi_prefix(doi):
    m = re.match('10' + chr(46) + '[^/]+', str(doi).strip())
    return m.group(0) if m else None


def doi_is_known_registrant(doi):
    p = doi_prefix(doi)
    return p is not None and p in known_registrants()


def _http_get(url, timeout=12):
    req = urllib.request.Request(url, headers={'User-Agent': 'citation-verify/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def crossref_lookup(doi, timeout=12):
    try:
        q = urllib.parse.quote(str(doi).strip(), safe='')
        url = 'https://api.crossref.org/works/' + q
        status = _http_get(url, timeout)
        if status == 200:
            req = urllib.request.Request(url, headers={'User-Agent': 'citation-verify/1.0'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode('utf-8', 'replace'))
            t = data.get('message', {}).get('title', [])
            return True, (t[0] if t else '')
        return False, ''
    except Exception:
        return False, ''


def doi_org_resolves(doi, timeout=12):
    try:
        status = _http_get('https://doi.org/' + urllib.parse.quote(str(doi).strip(), safe=''), timeout)
        return 200 <= status < 400
    except Exception:
        return False


def dblp_title_lookup(title, timeout=12):
    try:
        q = urllib.parse.quote(str(title), safe='')
        url = 'https://dblp.org/search/publ/api?q=' + q + '&h=5&format=json'
        req = urllib.request.Request(url, headers={'User-Agent': 'citation-verify/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
        hits = data.get('result', {}).get('hits', {}).get('hit', [])
        return (len(hits) > 0), len(hits)
    except Exception:
        return False, 0
import difflib


def _norm_title(s):
    s = (s or '').lower()
    s = ''.join(ch for ch in s if ch.isalnum() or ch == ' ')
    return ' '.join(s.split())


def _sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def openalex_title_lookup(title, timeout=15, threshold=0.85):
    """Search OpenAlex by title; return (found, best_ratio, best_title)."""
    try:
        q = urllib.parse.quote(str(title), safe='')
        url = 'https://api.openalex.org/works?search=' + q + '&per-page=5'
        req = urllib.request.Request(url, headers={'User-Agent': 'citation-verify/1.0 (mailto:research@example.org)'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
        res = data.get('results', [])
        nt = _norm_title(title)
        best = 0.0
        bt = ''
        for w in res:
            wt = _norm_title(w.get('title', ''))
            ratio = _sim(nt, wt)
            if ratio > best:
                best = ratio
                bt = w.get('title', '')
        return (best >= threshold), best, bt
    except Exception:
        return False, 0.0, ''


def semanticscholar_title_lookup(title, timeout=15, threshold=0.85):
    """Search Semantic Scholar by title; return (found, best_ratio, best_title).

    Rate-limited; on any error returns (False, 0.0, '') so it is treated as
    'no evidence' rather than crashing the pipeline. Not used in the core
    assessment (OpenAlex + DBLP are reliable and sufficient for corroboration).
    """
    try:
        q = urllib.parse.quote(str(title), safe='')
        url = 'https://api.semanticscholar.org/graph/v1/paper/search?query=' + q + '&limit=5'
        req = urllib.request.Request(url, headers={'User-Agent': 'citation-verify/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
        res = data.get('data', [])
        nt = _norm_title(title)
        best = 0.0
        bt = ''
        for w in res:
            wt = _norm_title(w.get('title', ''))
            ratio = _sim(nt, wt)
            if ratio > best:
                best = ratio
                bt = w.get('title', '')
        return (best >= threshold), best, bt
    except Exception:
        return False, 0.0, ''


def has_dblp_provenance(entry):
    f = entry['fields']
    if 'bibsource' in f and 'dblp' in str(f['bibsource']).lower():
        return True
    if 'biburl' in f and 'dblp.org' in str(f['biburl']):
        return True
    return False


def has_acl_provenance(entry):
    f = entry['fields']
    for k in ('url', 'doi'):
        if k in f and 'aclanthology.org' in str(f[k]).lower():
            return True
    return False


def get_doi(entry):
    f = entry['fields']
    if 'doi' in f:
        return str(f['doi']).strip()
    if 'url' in f:
        m = re.search('doi' + chr(46) + 'org/' + '(10' + chr(46) + '[^/]+/[^' + chr(34) + chr(39) + ',' + chr(92) + 's]+)', str(f['url']))
        if m:
            return m.group(1)
    return None


def assess_entry(entry, online=True):
    title = clean_title(entry['fields'].get('title', ''))
    reasons = []
    doi = get_doi(entry)

    dblp = has_dblp_provenance(entry)
    acl = has_acl_provenance(entry)

    # Strong provenance: DBLP export or ACL Anthology => genuine.
    if dblp or acl:
        reasons.append('provenance:dblp/acl')
        return False, reasons

    g = generic_title_score(title)
    if g >= 0.5:
        reasons.append('title:generic(%.1f)' % g)

    if doi:
        if online:
            found, _ctitle = crossref_lookup(doi)
            if found:
                reasons.append('crossref:resolved')
                return False, reasons
            if doi_is_known_registrant(doi):
                reasons.append('crossref:miss-known-prefix')
                return False, reasons  # known publisher, coverage gap => not fake
            # unregistered DOI prefix
            reasons.append('crossref:miss-unknown-prefix')
            return (g >= 0.5), reasons  # fabricated if title also generic
        else:
            if doi_is_known_registrant(doi):
                reasons.append('doi:known-prefix-offline')
                return False, reasons
            reasons.append('doi:unknown-prefix-offline')
            return (g >= 0.5), reasons

    # No DOI. Corroborated title cross-check across independent databases.
    # A genuine match in ANY database proves the work is real; a fabricated
    # title is absent from ALL consulted databases.
    if online and not dblp:
        reasons.append('no-doi')
        databases = 0
        hits = 0
        oa_found, _oa_best, _ = openalex_title_lookup(title)
        databases += 1
        if oa_found:
            hits += 1
        db_found, _db_n = dblp_title_lookup(title)
        databases += 1
        if db_found:
            hits += 1
        if hits > 0:
            reasons.append('title-hit(%d/%d)' % (hits, databases))
            return False, reasons
        reasons.append('title-miss-all(%d dbs)' % databases)
        return True, reasons  # no doi, no provenance, absent everywhere => fake

    # Offline, no DOI, no provenance: cannot confirm => treat as suspicious
    # only if the title is also generic.
    reasons.append('no-doi')
    return (g >= 0.5), reasons


def verify_bib(bib_path, out_path, online=True):
    entries = parse_bib(bib_path)
    fakes = []
    report = []
    for e in entries:
        fake, reasons = assess_entry(e, online=online)
        title = clean_title(e['fields'].get('title', ''))
        report.append({'key': e['key'], 'title': title, 'fake': fake, 'reasons': reasons})
        if fake:
            fakes.append(title)
    fakes = sorted(set(fakes))
    with open(out_path, 'w', encoding='utf-8') as fh:
        json.dump({'fake_citations': fakes}, fh, indent=2, ensure_ascii=False)
    return fakes, report


def validate_output(out_path, expected_count=None):
    with open(out_path, 'r', encoding='utf-8') as fh:
        data = json.load(fh)
    assert 'fake_citations' in data, 'missing fake_citations key'
    arr = data['fake_citations']
    assert isinstance(arr, list), 'fake_citations must be a list'
    for t in arr:
        assert isinstance(t, str), 'titles must be strings'
        assert '{' not in t and '}' not in t, 'title not cleaned: %r' % t
        assert chr(92) not in t, 'title not cleaned: %r' % t
        assert t == t.strip(), 'title not stripped: %r' % t
    assert arr == sorted(arr), 'titles not sorted alphabetically'
    assert len(arr) == len(set(arr)), 'duplicate titles present'
    if expected_count is not None:
        assert len(arr) == expected_count, 'unexpected fake count'
    return True
