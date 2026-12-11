"""
Utility functions for enterprise data retrieval.

These functions operate on enterprise data exports with a known schema:
- metadata/employee.json: dict keyed by employee_id -> {employee_id, name, role, location, org}
- products/<Product>.json: dict with keys: slack, documents, meeting_transcripts, meeting_chats, urls, prs

Each function is small and independently testable.
"""
import json
import re
from collections import defaultdict


def load_json(path):
    """Load a JSON file."""
    with open(path, 'r') as f:
        return json.load(f)


def load_employee_map(metadata_dir):
    """Load employee metadata and return {employee_id: {name, role, ...}}."""
    return load_json(f"{metadata_dir}/employee.json")


def find_documents_by_type(product_data, doc_type):
    """Find all documents of a given type in a product's data.
    
    Args:
        product_data: dict with 'documents' key
        doc_type: string to match against document 'type' field
    
    Returns:
        list of matching document dicts
    """
    docs = product_data.get('documents', [])
    return [d for d in docs if d.get('type', '').lower() == doc_type.lower()]


def get_document_authors(docs):
    """Extract unique author employee IDs from a list of documents.
    
    Args:
        docs: list of document dicts with 'author' field
    
    Returns:
        list of unique author employee IDs (preserving order of first appearance)
    """
    authors = []
    for d in docs:
        a = d.get('author')
        if a and a not in authors:
            authors.append(a)
    return authors


def find_review_meeting(product_data, doc_type):
    """Find the meeting transcript that reviews a document of the given type.
    
    The meeting transcript has a 'document_type' field that matches the doc type,
    and contains feedback discussion in its 'transcript' text.
    
    Args:
        product_data: dict with 'meeting_transcripts' key
        doc_type: string to match against transcript 'document_type' field
    
    Returns:
        list of matching transcript dicts
    """
    transcripts = product_data.get('meeting_transcripts', [])
    return [t for t in transcripts if t.get('document_type', '').lower() == doc_type.lower()]


def extract_transcript_speakers(transcript_text):
    """Extract the set of names who spoke in a transcript.
    
    Transcript format: lines like "Name: text" where Name is a person's name.
    
    Args:
        transcript_text: the full transcript string
    
    Returns:
        set of speaker names
    """
    speakers = set()
    for line in transcript_text.split('\n'):
        line = line.strip()
        if ':' in line:
            name_part = line.split(':', 1)[0].strip()
            # Filter out non-speaker lines (e.g., "Attendees", "Transcript")
            if name_part and not name_part.lower() in ('attendees', 'transcript', 'date'):
                # Names are typically Title Case words
                if name_part[0].isupper() and len(name_part) > 2:
                    speakers.add(name_part)
    return speakers


def map_names_to_eids(names, employee_map):
    """Map a set of names to employee IDs using the employee metadata.
    
    Args:
        names: set/list of person names
        employee_map: dict {employee_id: {name, role, ...}}
    
    Returns:
        dict {name: [list of matching eids]} (names may be ambiguous)
    """
    name_to_eids = defaultdict(list)
    for eid, info in employee_map.items():
        name = info.get('name', '')
        if name in names:
            name_to_eids[name].append(eid)
    return dict(name_to_eids)


def get_transcript_participants(transcript):
    """Get the participant employee IDs from a transcript record.
    
    Args:
        transcript: dict with 'participants' field (list of eids)
    
    Returns:
        list of participant eids
    """
    return transcript.get('participants', [])


def search_slack_messages(product_data, keywords, case_sensitive=False):
    """Search slack messages for records containing any of the keywords.
    
    Args:
        product_data: dict with 'slack' key
        keywords: list of strings to search for
        case_sensitive: whether to do case-sensitive matching
    
    Returns:
        list of (channel_name, user_id, timestamp, text) tuples
    """
    results = []
    for m in product_data.get('slack', []):
        user = m['Message']['User']
        text = user.get('text', '')
        search_text = text if case_sensitive else text.lower()
        for kw in keywords:
            kw_search = kw if case_sensitive else kw.lower()
            if kw_search in search_text:
                results.append({
                    'channel': m['Channel']['name'],
                    'user_id': user.get('userId'),
                    'timestamp': user.get('timestamp'),
                    'text': text,
                    'message_id': m.get('id')
                })
                break
    return results


def extract_urls_from_text(text):
    """Extract URLs from a text string.
    
    Args:
        text: string to search for URLs
    
    Returns:
        list of URL strings
    """
    return re.findall(r'https?://[\w\-./?=%&]+', text)


def find_demo_urls(product_data, competitor_names):
    """Find demo URLs for specific competitor products.
    
    Searches both the 'urls' category and slack messages for URLs
    that are associated with the given competitor names.
    
    Args:
        product_data: dict with 'urls' and 'slack' keys
        competitor_names: list of competitor product names (e.g., ['PersonaAI'])
    
    Returns:
        list of URL strings (deduplicated, preserving order)
    """
    urls = []
    
    # Search the urls category
    for u in product_data.get('urls', []):
        link = u.get('link', '')
        desc = u.get('description', '').lower()
        for comp in competitor_names:
            comp_lower = comp.lower()
            # Check if the URL or description relates to this competitor
            if comp_lower in link.lower() or comp_lower in desc:
                if link not in urls:
                    urls.append(link)
                break
    
    # Search slack messages for demo URLs shared with competitor context
    for m in product_data.get('slack', []):
        user = m['Message']['User']
        text = user.get('text', '')
        found_urls = extract_urls_from_text(text)
        for url in found_urls:
            # Check if the message context mentions a competitor
            for comp in competitor_names:
                if comp.lower() in text.lower():
                    if url not in urls:
                        urls.append(url)
                    break
    
    return urls


def identify_competitor_insight_contributors(product_data, competitor_names, employee_map):
    """Identify team members who provided substantive insights on competitor strengths/weaknesses.
    
    A contributor is someone whose slack message:
    1. Mentions a competitor product
    2. Contains analytical content about strengths, weaknesses, features, or limitations
    
    Pure acknowledgements (e.g., "thanks for the insights") are excluded.
    
    Args:
        product_data: dict with 'slack' key
        competitor_names: list of competitor product names
        employee_map: dict {employee_id: {name, role, ...}}
    
    Returns:
        list of employee IDs who provided substantive insights
    """
    # Keywords indicating substantive analytical content
    analytical_keywords = [
        'strength', 'weakness', 'feature', 'advantage', 'disadvantage',
        'issue', 'concern', 'limitation', 'problem', 'benefit', 'challenge',
        'superior', 'inferior', 'lack', 'struggle', 'barrier', 'complex',
        'limited', 'requires', 'cost', 'privacy', 'accuracy', 'learning curve',
        'data input', 'integration', 'support', 'algorithm', 'analytics',
        'personalization', 'recommendation', 'segmentation', 'a/b testing',
        'real-time', 'machine learning', 'predictive', 'granularity',
        'transparency', 'trust', 'dependency', 'inconsistenc', 'niche',
        'setup', 'language support', 'high traffic', 'extensive data'
    ]
    
    # Keywords indicating mere acknowledgement (not substantive insight)
    acknowledgement_patterns = [
        r'^thanks for the insights',
        r'^great question',
        r'^sure, ',
        r'^you\'re right',
        r'^absolutely, ',
        r'^i second',
        r'^i agree',
        r'^no problem',
        r'^let\'s keep the conversation',
        r'^good question'
    ]
    
    contributors = []
    
    for m in product_data.get('slack', []):
        user = m['Message']['User']
        text = user.get('text', '')
        text_lower = text.lower()
        user_id = user.get('userId', '')
        
        # Skip bot messages
        if 'bot' in user_id.lower():
            continue
        
        # Check if message mentions a competitor
        mentions_competitor = any(comp.lower() in text_lower for comp in competitor_names)
        if not mentions_competitor:
            continue
        
        # Check if message contains analytical content
        has_analytical = any(kw in text_lower for kw in analytical_keywords)
        if not has_analytical:
            continue
        
        # Exclude pure acknowledgements
        is_ack = False
        for pattern in acknowledgement_patterns:
            if re.match(pattern, text_lower.strip()):
                is_ack = True
                break
        if is_ack:
            continue
        
        # Check if the message is primarily a question (asking others, not providing insight)
        # Questions that end with '?' and start with interrogatives are less likely to be insights
        stripped = text.strip()
        if stripped.endswith('?') and any(stripped.lower().startswith(w) for w in ['what', 'how', 'why', 'can you', 'could you', 'do they', 'does it', 'are there', 'is there']):
            # It's a question, not an insight
            continue
        
        if user_id not in contributors:
            contributors.append(user_id)
    
    return contributors


def identify_competitors(product_data, product_name):
    """Identify competitor product names from a product's data.
    
    Searches slack messages and documents for competitor mentions.
    Competitors are external product names (not the product itself).
    
    Args:
        product_data: dict with 'slack' and 'documents' keys
        product_name: the name of the product (to exclude self-references)
    
    Returns:
        list of competitor product names
    """
    # Common competitor indicator phrases
    competitor_indicators = [
        'competitor product',
        'competitor that',
        'competitor gaining',
        'competitor with',
        'competitor offering',
        'a competitor',
        'the competitor'
    ]
    
    competitors = set()
    
    for m in product_data.get('slack', []):
        user = m['Message']['User']
        text = user.get('text', '')
        text_lower = text.lower()
        
        for indicator in competitor_indicators:
            idx = text_lower.find(indicator)
            if idx != -1:
                # Extract the product name that follows the indicator
                # Pattern: "competitor product that's" or "competitor product X"
                after = text[idx:idx+200]
                # Look for capitalized product names
                # Pattern: "about [Name], a competitor" or "about [Name], a competitor product"
                match = re.search(r'about\s+([A-Z][\w]*[A-Za-z]+)\s*,\s*a\s+competitor', text)
                if match:
                    name = match.group(1)
                    if name.lower() != product_name.lower():
                        competitors.add(name)
    
    # Also check for demo URLs that suggest competitor products
    for u in product_data.get('urls', []):
        link = u.get('link', '')
        desc = u.get('description', '').lower()
        if 'demo' in desc and 'competitor' not in desc:
            # Extract domain name as potential competitor
            domain_match = re.match(r'https?://([\w\-]+)\.', link)
            if domain_match:
                domain = domain_match.group(1)
                # Skip internal domains
                if 'sf-internal' not in domain and 'internal' not in domain:
                    # Capitalize the domain name as a product name guess
                    pass
    
    return list(competitors)


def write_answer_json(answers, output_path):
    """Write the answer dictionary to a JSON file.
    
    Args:
        answers: dict {question_id: {"answer": [...], "tokens": "..."}}
        output_path: path to write the JSON file
    """
    with open(output_path, 'w') as f:
        json.dump(answers, f, indent=4)
    return output_path


def validate_answer(answer_dict):
    """Validate the answer dictionary structure.
    
    Checks:
    - Each question has 'answer' and 'tokens' keys
    - 'answer' is a list
    - All items in 'answer' are strings
    
    Args:
        answer_dict: the answer dictionary to validate
    
    Returns:
        (bool, list of error strings)
    """
    errors = []
    for qid, qdata in answer_dict.items():
        if not isinstance(qdata, dict):
            errors.append(f"{qid}: not a dict")
            continue
        if 'answer' not in qdata:
            errors.append(f"{qid}: missing 'answer' key")
        elif not isinstance(qdata['answer'], list):
            errors.append(f"{qid}: 'answer' is not a list")
        else:
            for i, item in enumerate(qdata['answer']):
                if not isinstance(item, str):
                    errors.append(f"{qid}: answer[{i}] is not a string: {type(item)}")
        if 'tokens' not in qdata:
            errors.append(f"{qid}: missing 'tokens' key")
    return (len(errors) == 0, errors)
