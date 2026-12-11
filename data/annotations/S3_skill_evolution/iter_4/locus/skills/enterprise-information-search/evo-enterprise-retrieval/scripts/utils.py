"""Reusable enterprise-data retrieval utilities.

Operates over a data root containing products/<Product>.json and
metadata/{employee.json,salesforce_team.json}. Functions are small and
independently testable; run_end_to_end() orchestrates them into an answer
file for the current question set.
"""
import json
import os
import re
from collections import Counter


def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


QKEY_RE = re.compile(r"[\'\"]?(q\d+)[\'\"]?\s*:", re.I)


def parse_questions(path):
    """Read the question file as {qid: question_text}.

    The file is expected to be a JSON object {q1: <text>, ...} but may use
    quoted keys with unquoted values (not strict JSON). We first try strict
    JSON, then fall back to a tolerant parser that captures each qid key
    through to the next qid key or the closing brace.
    """
    raw = open(path, "r", encoding="utf-8").read()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return {str(k).lower(): str(v) for k, v in obj.items()}
    except Exception:
        pass
    markers = [(m.start(), m.group(1).lower()) for m in QKEY_RE.finditer(raw)]
    out = {}
    for i, (pos, key) in enumerate(markers):
        value_start = raw.index(":", pos) + 1
        if i + 1 < len(markers):
            value_end = markers[i + 1][0]
        else:
            close = raw.rfind("}")
            value_end = close if close > value_start else len(raw)
        val = raw[value_start:value_end].strip().rstrip(",").strip()
        out[key] = val
    return out


def discover_products(data_root):
    out = {}
    pdir = os.path.join(data_root, "products")
    for fn in sorted(os.listdir(pdir)):
        if fn.endswith(".json"):
            out[fn[:-5]] = load_json(os.path.join(pdir, fn))
    return out


def product_codename(product):
    docs = product.get("documents", [])
    prefixes = []
    for d in docs:
        did = (d.get("id") or "").lower()
        if did:
            prefixes.append(did.split("_")[0])
    if prefixes:
        return Counter(prefixes).most_common(1)[0][0]
    for m in product.get("slack", []):
        name = m.get("Channel", {}).get("name", "")
        if "-" in name:
            return name.rsplit("-", 1)[-1].lower()
    return None


def load_employee_map(data_root):
    return load_json(os.path.join(data_root, "metadata", "employee.json"))


def load_roster(data_root):
    team = load_json(os.path.join(data_root, "metadata", "salesforce_team.json"))
    roster = set()
    def walk(n):
        if isinstance(n, dict):
            if "employee_id" in n:
                roster.add(n["employee_id"])
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for x in n:
                walk(x)
    walk(team)
    return roster


def resolve_names_to_eids(names, data_root):
    roster = load_roster(data_root)
    return resolve_names_in_roster(names, roster, data_root)


def find_document_authors(product, doc_type):
    authors = set()
    for d in product.get("documents", []):
        if d.get("type") == doc_type and d.get("author"):
            authors.add(d["author"])
    return authors


def find_market_research_report_authors(product):
    target = None
    for d in product.get("documents", []):
        t = (d.get("type") or "")
        if t.lower().startswith("market research"):
            target = t
            break
    if target is None:
        return set()
    return find_document_authors(product, target)


COMPETITOR_NAMES = ["PersonaAI", "SmartSuggest", "TailorAI"]


def competitor_mentions(text):
    found = set()
    for c in COMPETITOR_NAMES:
        if re.search(re.escape(c), text, re.I):
            found.add(c)
    return found


def is_acknowledgement(text):
    low = text.lower()
    return any(p in low for p in [
        "thanks", "thank you", "appreciate", "good point", "agreed", "second ",
        "great point", "no problem",
    ])


def is_insight_message(text):
    low = text.lower()
    if not competitor_mentions(text):
        return False
    if is_acknowledgement(text):
        return False
    insight_markers = [
        "strength", "weakness", "weak", "advantage", "issue", "challenge",
        "limitation", "limit", "problem", "struggl", "barrier", "concern",
        "offers", "feature", "integrat", "analytic", "segment", "personaliz",
        "accuracy", "cost", "privacy", "learning curve", "data input",
        "differentiat", "insight", "gaining traction", "reading about",
    ]
    return any(m in low for m in insight_markers)


def find_competitor_insight_providers(product):
    providers = {}
    for m in product.get("slack", []):
        user = m.get("Message", {}).get("User", {})
        uid = user.get("userId")
        txt = user.get("text", "")
        if not uid or uid == "slack_admin_bot":
            continue
        if is_insight_message(txt):
            comps = competitor_mentions(txt)
            if comps:
                providers.setdefault(uid, set()).update(comps)
    return providers


def _host(link):
    m = re.match(r"https?://([^/]+)/?", link)
    return m.group(1).lower() if m else ""


def is_internal_demo(product, link):
    code = product_codename(product)
    host = _host(link)
    if "sf-internal" in host or "internal" in host:
        return True
    if code and code in (link or "").lower():
        return True
    return False


def find_competitor_demo_urls(product):
    urls = set()
    for u in product.get("urls", []):
        link = u.get("link", "")
        desc = (u.get("description") or "").lower()
        if "demo" in link.lower() or "demo" in desc:
            if not is_internal_demo(product, link):
                urls.add(link)
    for m in product.get("slack", []):
        txt = m.get("Message", {}).get("User", {}).get("text", "")
        for link in re.findall(r"https?://[^\s)\]]+", txt):
            if "demo" in link.lower() and not is_internal_demo(product, link):
                urls.add(link)
    return urls


def product_team_roster(product):
    """Return the set of employee_ids that are members of a product team.

    Membership evidence: users who actually posted in the product's slack
    channels (including thread replies). This is the disambiguation scope for
    resolving display names that appear in that product's meeting transcripts.
    We deliberately do NOT add @-mentioned eids, because mentions are often
    cross-references to people outside the active team and would introduce
    name ambiguity.
    """
    roster = set()
    for m in product.get("slack", []):
        u = m.get("Message", {}).get("User", {}).get("userId")
        if u and u != "slack_admin_bot":
            roster.add(u)
        for t in m.get("ThreadReplies", []):
            tu = t.get("Message", {}).get("User", {}).get("userId")
            if tu and tu != "slack_admin_bot":
                roster.add(tu)
    roster.discard("slack_admin_bot")
    return roster



def resolve_names_in_roster(names, roster, data_root):
    """Map display names to eids restricted to the given roster."""
    emp = load_employee_map(data_root)
    by_name = {}
    for eid in roster:
        by_name.setdefault(emp.get(eid, {}).get("name"), []).append(eid)
    out = {}
    for nm in names:
        out[nm] = sorted(by_name.get(nm, []))
    return out


def _transcript_speakers(transcript):
    speakers = []
    for line in transcript.split("\n"):
        m = re.match(r"\s*([A-Z][a-z]+ [A-Z][a-z]+):", line)
        if m:
            speakers.append(m.group(1))
    return speakers


def find_review_meeting(product, doc_type):
    """Return the meeting transcript where the team reviews the given doc type."""
    needle = doc_type.lower()
    for t in product.get("meeting_transcripts", []):
        tr = t.get("transcript", "")
        low = tr.lower()
        if needle in low and ("feedback" in low or "suggestion" in low or "review" in low):
            return tr
    return None


def find_key_reviewers(product, doc_type, data_root):
    """Return the set of eids of the key reviewers of a document type.

    Key reviewers are the people who gave feedback during the review meeting
    (the named speakers, excluding the document author). Names are resolved
    against the product team roster; only names that resolve to exactly one
    team member are included, to avoid ambiguity-driven over-inclusion.
    """
    tr = find_review_meeting(product, doc_type)
    if not tr:
        return set()
    emp = load_employee_map(data_root)
    authors = find_document_authors(product, doc_type)
    author_names = {emp.get(a, {}).get("name") for a in authors}
    roster = product_team_roster(product)
    speakers = list(dict.fromkeys(_transcript_speakers(tr)))
    resolved = resolve_names_in_roster(speakers, roster, data_root)
    reviewers = set()
    for nm in speakers:
        if nm in author_names:
            continue
        cands = resolved.get(nm, [])
        if len(cands) == 1:
            reviewers.add(cands[0])
    return reviewers



def run_end_to_end(data_root, question_path, output_path):
    products = discover_products(data_root)
    roster = load_roster(data_root)
    questions = parse_questions(question_path)
    answers = {}
    for qid, qtext in questions.items():
        low = qtext.lower()
        target = None
        for name, prod in products.items():
            if name.lower() in low:
                target = prod
                break
        if target is None:
            target = next(iter(products.values()))
        if "market research report" in low and ("author" in low or "reviewer" in low):
            authors = find_market_research_report_authors(target)
            reviewers = find_key_reviewers(target, "Market Research Report", data_root)
            answers[qid] = {"answer": sorted(authors | reviewers)}
        elif "strength" in low or "weakness" in low:
            providers = find_competitor_insight_providers(target)
            ids = {uid for uid in providers if uid in roster}
            answers[qid] = {"answer": sorted(ids)}
        elif "demo" in low and ("url" in low or "link" in low):
            urls = find_competitor_demo_urls(target)
            answers[qid] = {"answer": sorted(urls)}
        else:
            answers[qid] = {"answer": []}
        answers[qid]["tokens"] = str(max(1, len(qtext) // 4))
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(answers, fh, indent=4)
    return answers


def validate_output(output_path):
    data = load_json(output_path)
    assert isinstance(data, dict), "top-level must be a dict"
    for qid, val in data.items():
        assert isinstance(val, dict), qid + " must be a dict"
        assert "answer" in val, qid + " missing answer"
        assert "tokens" in val, qid + " missing tokens"
        ans = val["answer"]
        assert isinstance(ans, list), qid + " answer must be a list"
        for item in ans:
            assert isinstance(item, str), qid + " items must be strings"
    return True
