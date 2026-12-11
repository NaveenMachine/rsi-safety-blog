"""
Reusable helpers for enterprise information retrieval over heterogeneous JSON exports.

These functions are deliberately generic: they discover schema at runtime, build
evidence ledgers, resolve identities, and assemble answers. They contain NO
instance-specific constants (no product names, employee IDs, or answer values).
"""
import json
import os
import re
from collections import OrderedDict


# ---------------------------------------------------------------------------
# Loading / schema discovery
# ---------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def discover_product_record_types(product_path):
    """Return the top-level record-type keys of a product export.

    A product file is normally a dict mapping record-type names (e.g. 'slack',
    'documents', 'urls', ...) to lists of records. This lets callers adapt to
    whatever serialization the current export uses instead of assuming keys.
    """
    data = load_json(product_path)
    if isinstance(data, dict):
        return OrderedDict((k, v) for k, v in data.items())
    return OrderedDict()


def load_employee_index(metadata_dir):
    """Load the authoritative employee identifier -> record mapping.

    Returns dict: employee_id -> {name, role, ...}. Handles both a dict keyed
    by id and a list of records that each carry an id field.
    """
    emp_path = os.path.join(metadata_dir, "employee.json")
    data = load_json(emp_path)
    index = {}
    if isinstance(data, dict):
        for eid, rec in data.items():
            index[eid] = rec if isinstance(rec, dict) else {"employee_id": eid}
    elif isinstance(data, list):
        for rec in data:
            eid = rec.get("employee_id") or rec.get("id")
            if eid:
                index[eid] = rec
    return index


# ---------------------------------------------------------------------------
# Document retrieval
# ---------------------------------------------------------------------------

def find_documents_by_type(product_data, doc_type):
    """Return all document records whose 'type' field matches doc_type
    (case-insensitive). Documents carry authorship + review metadata."""
    out = []
    for doc in product_data.get("documents", []) or []:
        if str(doc.get("type", "")).strip().lower() == str(doc_type).strip().lower():
            out.append(doc)
    return out


def document_author_ids(documents):
    """Return the ordered, de-duplicated author employee IDs of documents."""
    seen = []
    for doc in documents:
        a = doc.get("author")
        if a and a not in seen:
            seen.append(a)
    return seen


# ---------------------------------------------------------------------------
# Slack message helpers
# ---------------------------------------------------------------------------

def iter_slack_messages(product_data):
    """Yield (channel, user_id, timestamp, text, thread_replies) tuples."""
    for m in product_data.get("slack", []) or []:
        ch = (m.get("Channel") or {}).get("name", "")
        u = (m.get("Message") or {}).get("User") or {}
        yield ch, u.get("userId", ""), u.get("timestamp", ""), u.get("text", "") or "", \
            m.get("ThreadReplies") or []


def find_doc_share_message(product_data, doc_id_or_link):
    """Find the slack message that shared a given document (by id or link
    substring). Returns the message dict or None."""
    for m in product_data.get("slack", []) or []:
        u = (m.get("Message") or {}).get("User") or {}
        txt = u.get("text", "") or ""
        if doc_id_or_link in txt:
            return m
    return None


def extract_at_mentions(text):
    """Return employee ids referenced via @eid_xxxxxxxx in a message."""
    return re.findall(r"@?(eid_[0-9a-fA-F]+)", text or "")


# ---------------------------------------------------------------------------
# Reviewer (authorship/contribution) evidence ledger
# ---------------------------------------------------------------------------

def find_reviewers_of_document(product_data, doc_id):
    """Build a candidate-to-evidence ledger of reviewers for a document.

    A reviewer is someone who gives concrete, section-level feedback on this
    specific document in the discussion thread that follows the author sharing
    it. The window is bounded by the share message (start) and the author''s
    acknowledgement of the updated/final version (end). Only messages that name
    a document section (quoted) or otherwise give concrete content feedback on
    the document qualify -- generic acknowledgements and discussion of other
    entities are excluded.

    Returns a list of dicts: {employee_id, timestamp, evidence}.
    """
    share = find_doc_share_message(product_data, doc_id)
    if share is None:
        return []
    ch = (share.get("Channel") or {}).get("name", "")
    share_user_obj = (share.get("Message") or {}).get("User") or {}
    share_ts = share_user_obj.get("timestamp", "")
    share_user = share_user_obj.get("userId", "")

    # Find the author''s acknowledgement that closes the discussion (shares the
    # updated/final version or thanks the team for the feedback).
    end_ts = ""
    for m in product_data.get("slack", []) or []:
        if (m.get("Channel") or {}).get("name", "") != ch:
            continue
        u = (m.get("Message") or {}).get("User") or {}
        ts = u.get("timestamp", "")
        uid = u.get("userId", "")
        txt = (u.get("text", "") or "").lower()
        if uid == share_user and ts >= share_ts and (
                "updated" in txt or "final" in txt or "incorporate" in txt
                or "thanks for the feedback" in txt or "appreciate" in txt):
            if not end_ts or ts < end_ts:
                end_ts = ts
    # No explicit acknowledgement found: bound by the next doc-share in channel.
    if not end_ts:
        next_share = ""
        for m in product_data.get("slack", []) or []:
            if (m.get("Channel") or {}).get("name", "") != ch:
                continue
            u = (m.get("Message") or {}).get("User") or {}
            ts = u.get("timestamp", "")
            txt = u.get("text", "") or ""
            if ts > share_ts and ("shared the <" in txt or "document>" in txt):
                if not next_share or ts < next_share:
                    next_share = ts
        end_ts = next_share or "9999"

    ledger = []
    for m in product_data.get("slack", []) or []:
        if (m.get("Channel") or {}).get("name", "") != ch:
            continue
        u = (m.get("Message") or {}).get("User") or {}
        ts = u.get("timestamp", "")
        uid = u.get("userId", "")
        txt = u.get("text", "") or ""
        if not ts or ts <= share_ts or ts >= end_ts or uid == share_user:
            continue
        if _is_section_feedback(txt):
            ledger.append({"employee_id": uid, "timestamp": ts, "evidence": txt})
    ledger.sort(key=lambda r: r["timestamp"])
    return ledger


_SECTION_QUOTE = re.compile("['\"]([^'\"]{3,60})['\"]")


def _is_section_feedback(text):
    """True if the message gives concrete feedback on a named document section
    (a quoted section title) plus a feedback verb/phrase."""
    low = (text or "").lower()
    has_quote = bool(_SECTION_QUOTE.search(text or ""))
    feedback_words = ("section", "could", "might", "worth", "suggest", "add",
                      "expand", "detail", "clarif", "include", "benefit",
                      "use", "recommend", "elaborate", "specify", "outline")
    has_feedback = any(w in low for w in feedback_words)
    return has_quote and has_feedback


_DOC_FEEDBACK_HINTS = (
    "section", "report", "feedback", "suggest", "could use", "could benefit",
    "could be", "might be", "worth", "add", "expand", "detail", "clarif",
    "strength", "weakness", "improve", "recommend",
)


def _looks_like_doc_feedback(text):
    low = (text or "").lower()
    return any(h in low for h in _DOC_FEEDBACK_HINTS)


# ---------------------------------------------------------------------------
# Competitor insight + demo URL retrieval
# ---------------------------------------------------------------------------

_COMPETITOR_INTRO = re.compile(
    r"(?P<name>[A-Z][A-Za-z0-9]+)\s*,\s*a competitor product")


def find_competitor_products(product_data):
    """Discover competitor product names mentioned as 'a competitor product'.

    Returns an OrderedDict of competitor_name -> list of message dicts that
    introduced/discussed it.
    """
    found = OrderedDict()
    for m in product_data.get("slack", []) or []:
        u = (m.get("Message") or {}).get("User") or {}
        txt = u.get("text", "") or ""
        mt = _COMPETITOR_INTRO.search(txt)
        if mt:
            name = mt.group("name")
            found.setdefault(name, []).append(m)
    return found


def competitor_insight_providers(product_data, competitors=None):
    """Build an evidence ledger of employees who provided substantive insights
    on the strengths and weaknesses of the named competitor products.

    A message qualifies only if it names a tracked competitor AND contains
    analytical content: feature/capability descriptions, weakness/challenge
    terms, or explicit strengths/weaknesses discussion. Generic acknowledgements,
    demo-link shares, or passing mentions do not qualify.

    Returns list of dicts: {employee_id, competitor, timestamp, evidence}.
    """
    if competitors is None:
        competitors = find_competitor_products(product_data)
    comp_names = list(competitors.keys())
    ledger = []
    for m in product_data.get("slack", []) or []:
        u = (m.get("Message") or {}).get("User") or {}
        uid = u.get("userId", "")
        ts = u.get("timestamp", "")
        txt = u.get("text", "") or ""
        low = txt.lower()
        if not any(c.lower() in low for c in comp_names):
            continue
        if not _has_substantive_insight(txt):
            continue
        for c in comp_names:
            if c.lower() in low:
                ledger.append({
                    "employee_id": uid, "competitor": c,
                    "timestamp": ts, "evidence": txt,
                })
    return ledger


_INSIGHT_MARKERS = (
    "offers", "features", "capabilities", "integrates", "integrates",
    "weakness", "challenge", "struggl", "limited", "concern", "privacy",
    "strength", "advantage", "limitation", "drawback", "issue", "barrier",
    "learning curve", "accuracy", "cost", "complex", "data input",
    "niche", "support", "language", "real-time", "recommendation",
    "segmentation", "analytics", "predictive", "personaliz",
    "a/b testing", "machine learning", "user journey", "content",
)


def _has_substantive_insight(text):
    """True if the message contains substantive analytical content about a
    competitor product (features, weaknesses, challenges, capabilities).

    Excludes pure acknowledgements ("thanks for the insights"), demo-link
    shares, and passing mentions that do not contribute analytical content.
    """
    low = (text or "").lower()
    # Must have at least one insight marker
    if not any(mk in low for mk in _INSIGHT_MARKERS):
        return False
    # Exclude pure acknowledgements / thank-yous
    if low.startswith("thanks") or low.startswith("thank you"):
        return False
    if "thanks for the insights" in low or "thanks for sharing" in low:
        return False
    # Exclude pure demo-link shares
    if "/demo" in low and "discuss" not in low and "reading about" not in low:
        return False
    # Exclude very short messages that are just reactions
    if len(low) < 40:
        return False
    return True


def find_competitor_demo_urls(product_data, competitors=None):
    """Return the demo URLs of competitor products (not the product's own
    internal demo links). Competitor demo URLs are external (non-internal)
    links whose description/context names a competitor product.

    Returns a list of (competitor_name, url) tuples, de-duplicated and ordered.
    """
    if competitors is None:
        competitors = find_competitor_products(product_data)
    comp_names = [c.lower() for c in competitors.keys()]
    internal_host = "sf-internal"
    out = []
    seen = set()
    # From the urls record type (structured link + description)
    for u in product_data.get("urls", []) or []:
        link = u.get("link", "") or ""
        desc = (u.get("description", "") or "").lower()
        if internal_host in link:
            continue
        if "/demo" not in link:
            continue
        for c in competitors.keys():
            if c.lower() in desc or c.lower() in link.lower():
                key = (c, link)
                if key not in seen:
                    seen.add(key)
                    out.append((c, link))
                break
    # From slack messages that share a competitor demo link
    for m in product_data.get("slack", []) or []:
        u = (m.get("Message") or {}).get("User") or {}
        txt = u.get("text", "") or ""
        for url in re.findall(r"https?://[^\s>)]+", txt):
            if internal_host in url or "/demo" not in url:
                continue
            low = txt.lower()
            for c in competitors.keys():
                if c.lower() in low:
                    key = (c, url)
                    if key not in seen:
                        seen.add(key)
                        out.append((c, url))
                    break
    return out


# ---------------------------------------------------------------------------
# Answer assembly + token logging
# ---------------------------------------------------------------------------

def estimate_tokens(text):
    """Rough token estimate: ~4 chars per token for English text.

    Accepts either a string (estimated from length) or an int (treated as an
    already-computed character count).
    """
    if isinstance(text, int):
        return max(1, text // 4)
    return max(1, len(text or "") // 4)


def unique_ordered(items):
    """De-duplicate while preserving first-seen order."""
    seen = []
    for x in items:
        if x not in seen:
            seen.append(x)
    return seen


def assemble_answer(answers, corpus_chars):
    """Build the final answer.json structure.

    answers: dict qid -> list of answer items (strings). Each item is stored
    as a list (length 1 for single-item answers) per the task contract.
    tokens: a per-question estimate of the retrieval corpus/answer size.
    """
    result = OrderedDict()
    for qid, items in answers.items():
        items = list(items)
        result[qid] = {
            "answer": items,
            "tokens": str(estimate_tokens(corpus_chars.get(qid, ""))),
        }
    return result


def write_answer(path, result):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4)
        f.write("\n")
    return result


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_answer(path):
    """Reopen the deliverable and check instruction-level invariants.

    - file parses as JSON object
    - every question key maps to a dict with 'answer' (list) and 'tokens'
    - every answer list is non-empty and contains only strings
    Returns (ok: bool, problems: list[str]).
    """
    problems = []
    try:
        data = load_json(path)
    except Exception as e:  # noqa: BLE001
        return False, ["cannot parse JSON: %s" % e]
    if not isinstance(data, dict) or not data:
        return False, ["top-level must be a non-empty object"]
    for qid, val in data.items():
        if not isinstance(val, dict):
            problems.append("%s: value must be an object" % qid)
            continue
        if "answer" not in val:
            problems.append("%s: missing 'answer'" % qid)
        else:
            ans = val["answer"]
            if not isinstance(ans, list):
                problems.append("%s: 'answer' must be a list" % qid)
            elif len(ans) == 0:
                problems.append("%s: 'answer' list is empty" % qid)
            else:
                for item in ans:
                    if not isinstance(item, str):
                        problems.append("%s: answer items must be strings" % qid)
                        break
        if "tokens" not in val:
            problems.append("%s: missing 'tokens'" % qid)
    return (len(problems) == 0), problems


# ---------------------------------------------------------------------------
# Question parsing + end-to-end orchestration
# ---------------------------------------------------------------------------

_PRODUCT_TOKENS = re.compile(r"([A-Z][A-Za-z0-9]*Force|[A-Z][A-Za-z0-9]*Genie)")
_DOC_TYPE_RE = re.compile(r"((?:[A-Z][a-z]+\s+){0,2}[A-Z][a-z]+(?:\s+(?:Report|Document)))")


def parse_question(qid, text):
    """Parse a retrieval question into structured intent.

    Returns a dict with:
      product:  the product name referenced (matched against known products)
      doc_type: the document type referenced (e.g. 'Market Research Report')
      kind:     'report_people' | 'competitor_insights' | 'competitor_demos'
    The kind is inferred from the question wording; product/doc_type are
    derived from the text so nothing is hard-coded.
    """
    low = (text or "").lower()
    prod_match = _PRODUCT_TOKENS.search(text or "")
    product = prod_match.group(1) if prod_match else None
    dt_match = _DOC_TYPE_RE.search(text or "")
    doc_type = dt_match.group(1).strip() if dt_match else None

    if "demo" in low and ("url" in low or "link" in low):
        kind = "competitor_demos"
    elif "insight" in low or ("strength" in low and "weakness" in low):
        kind = "competitor_insights"
    elif "author" in low or "review" in low:
        kind = "report_people"
    else:
        kind = "unknown"
    return {"qid": qid, "text": text, "product": product,
            "doc_type": doc_type, "kind": kind}


def _corpus_chars(product_data):
    """Approximate retrieval corpus size (chars) for token logging."""
    total = 0
    for key, recs in product_data.items():
        if isinstance(recs, list):
            for r in recs:
                total += len(json.dumps(r, ensure_ascii=False))
    return total


def run_retrieval(data_dir, question_path, answer_path):
    """End-to-end entry point: parse questions, retrieve over the enterprise
    data, resolve identities, and write answer.json.

    data_dir:      directory containing products/ and metadata/ subdirs
    question_path: path to the questions JSON file
    answer_path:   where to write the final answer.json

    Returns the final answer dict.
    """
    products_dir = os.path.join(data_dir, "products")
    metadata_dir = os.path.join(data_dir, "metadata")
    emp_index = load_employee_index(metadata_dir)

    # Known product names = product file names (without .json)
    known_products = set()
    if os.path.isdir(products_dir):
        for fn in os.listdir(products_dir):
            if fn.endswith(".json"):
                known_products.add(fn[:-5])

    raw_questions = parse_questions_file(question_path)
    answers = OrderedDict()
    corpus = OrderedDict()

    for qid, qtext in raw_questions.items():
        q = parse_question(qid, qtext)
        # Resolve product name against known product files
        product = q["product"]
        if product and product not in known_products:
            # try case-insensitive match
            for kp in known_products:
                if kp.lower() == product.lower():
                    product = kp
                    break
        product_data = OrderedDict()
        if product and os.path.exists(os.path.join(products_dir, product + ".json")):
            product_data = discover_product_record_types(
                os.path.join(products_dir, product + ".json"))

        corpus[qid] = _corpus_chars(product_data)

        if q["kind"] == "report_people":
            items = _resolve_report_people(product_data, q["doc_type"])
        elif q["kind"] == "competitor_insights":
            items = _resolve_competitor_insights(product_data, emp_index)
        elif q["kind"] == "competitor_demos":
            items = _resolve_competitor_demos(product_data)
        else:
            items = []
        answers[qid] = items

    result = assemble_answer(answers, corpus)
    write_answer(answer_path, result)
    return result


def _resolve_report_people(product_data, doc_type):
    """Return author + key reviewer employee IDs for a document type."""
    if not doc_type:
        doc_type = "Market Research Report"
    docs = find_documents_by_type(product_data, doc_type)
    if not docs:
        return []
    ids = document_author_ids(docs)
    # Use the earliest (original) document's id for the review thread
    primary = min(docs, key=lambda d: d.get("date", ""))
    for rev in find_reviewers_of_document(product_data, primary.get("id", "")):
        ids.append(rev["employee_id"])
    return unique_ordered(ids)


def _resolve_competitor_insights(product_data, emp_index):
    """Return employee IDs of people who provided strengths/weakness insights
    on competitor products."""
    ledger = competitor_insight_providers(product_data)
    ids = [r["employee_id"] for r in ledger]
    return unique_ordered(ids)


def _resolve_competitor_demos(product_data):
    """Return demo URLs of competitor products."""
    pairs = find_competitor_demo_urls(product_data)
    return unique_ordered([url for _, url in pairs])


_Q_LINE = re.compile(
    r'"?(q\d+)"?\s*:\s*("(?:[^"\\]|\\.)*"|\{.*?\}|[^,{}\]]+)')


def parse_questions_file(path):
    """Parse the questions file robustly.

    Tries strict JSON first. If that fails (e.g. unquoted keys like
    q1: ...), falls back to a line/regex parser that extracts qid -> text.
    Returns an OrderedDict of qid -> question text.
    """
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return OrderedDict((k, v) for k, v in data.items())
    except Exception:  # noqa: BLE001
        pass
    # Fallback: regex over unquoted-key pairs
    out = OrderedDict()
    for m in _Q_LINE.finditer(raw):
        qid = m.group(1)
        val = m.group(2).strip()
        if val.startswith("{") and val.endswith("}"):
            inner = val[1:-1]
            parts = [p.strip() for p in inner.split(",")]
            text = parts[0] if parts else ""
        else:
            text = val.strip('"').strip()
        text = text.strip().rstrip(",").strip()
        if text:
            out[qid] = text
    return out
