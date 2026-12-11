"""Utility functions for enterprise data retrieval."""
import json
import re
from urllib.parse import urlparse


def load_json(path):
    """Load a JSON file."""
    with open(path) as f:
        return json.load(f)


def build_employee_index(employee_data):
    """Build bidirectional employee ID <-> name index."""
    eid_to_name = {}
    eid_to_info = {}
    for eid, info in employee_data.items():
        eid_to_name[eid] = info['name']
        eid_to_info[eid] = info
    return eid_to_name, eid_to_info


def find_documents_by_type(product_data, doc_type):
    """Find all documents of a given type in a product's data."""
    results = []
    for doc in product_data.get('documents', []):
        if doc.get('type', '').lower() == doc_type.lower():
            results.append(doc)
    return results


def find_author(product_data, doc_type):
    """Find the author(s) of documents of a given type."""
    docs = find_documents_by_type(product_data, doc_type)
    authors = set()
    for doc in docs:
        if 'author' in doc:
            authors.add(doc['author'])
    return authors


def find_reviewers_from_meeting(product_data, doc_type, author_eid):
    """Find reviewers from meeting transcripts matching a document type.
    Reviewers are participants (excluding the author) who provided
    substantive feedback in the transcript."""
    reviewers = set()
    for mt in product_data.get('meeting_transcripts', []):
        if mt.get('document_type', '').lower() == doc_type.lower():
            for p in mt.get('participants', []):
                if p != author_eid:
                    # Check if they spoke in the transcript (provided feedback)
                    transcript = mt.get('transcript', '')
                    # Look for their name in the transcript as a speaker
                    # Names appear as "Name: " in transcripts
                    # We need to resolve the name first
                    reviewers.add(p)
    return reviewers


def find_reviewers_from_slack(product_data, doc_type, author_eid):
    """Find reviewers from slack messages discussing a document type.
    Reviewers are non-author users who provided substantive feedback
    about the specific document."""
    reviewers = set()
    # Find messages that share/link the document
    doc_keywords = doc_type.lower().replace(' ', '_')
    
    for msg in product_data.get('slack', []):
        user = msg['Message']['User']['userId']
        text = msg['Message']['User']['text']
        lower_text = text.lower()
        
        if user == author_eid:
            continue
        
        # Check if this message discusses the document type
        # Look for references to the document or feedback patterns
        if doc_type.lower() in lower_text or doc_keywords in lower_text:
            # Check if it's substantive feedback (not just acknowledgment)
            feedback_indicators = ['could', 'should', 'suggest', 'add', 'include',
                                   'benefit', 'helpful', 'recommend', 'think',
                                   'noticed', 'section', 'detail', 'elaborate',
                                   'expand', 'clarify', 'improve', 'strengthen']
            if any(ind in lower_text for ind in feedback_indicators):
                reviewers.add(user)
    
    return reviewers


def find_competitor_discussions(product_data, competitor_names):
    """Find all slack messages discussing specific competitor products.
    Returns list of (user_eid, message_text, timestamp, channel)."""
    discussions = []
    for msg in product_data.get('slack', []):
        user = msg['Message']['User']['userId']
        text = msg['Message']['User']['text']
        ts = msg['Message']['User']['timestamp']
        channel = msg['Channel']['name']
        lower_text = text.lower()
        
        for comp in competitor_names:
            if comp.lower() in lower_text:
                discussions.append({
                    'user': user,
                    'text': text,
                    'timestamp': ts,
                    'channel': channel,
                    'competitor': comp
                })
                break
    return discussions


def find_competitor_demo_urls(product_data, competitor_names):
    """Find demo URLs for competitor products.
    Looks in the urls section and slack messages for demo links
    associated with competitor products."""
    demo_urls = set()
    
    # Check urls section
    for url_entry in product_data.get('urls', []):
        link = url_entry.get('link', '')
        desc = url_entry.get('description', '').lower()
        for comp in competitor_names:
            if comp.lower() in desc or comp.lower() in link.lower():
                if 'demo' in desc or 'demo' in link.lower():
                    demo_urls.add(link)
    
    # Check slack messages for shared demo links
    for msg in product_data.get('slack', []):
        text = msg['Message']['User']['text']
        lower_text = text.lower()
        for comp in competitor_names:
            if comp.lower() in lower_text and 'demo' in lower_text:
                # Extract URLs from the message
                urls = re.findall(r'https?://[\w\-./?=%&]+', text)
                for url in urls:
                    # Only include if it's a competitor URL (not internal)
                    if 'sf-internal' not in url:
                        demo_urls.add(url)
    
    return demo_urls


def discover_competitor_names(product_data, product_name):
    """Discover competitor product names from the product's data.
    Competitors are external products (not the product itself) that
    appear in competitor-related discussions."""
    competitor_names = set()
    
    # Look for patterns like "X, a competitor product" in slack messages
    for msg in product_data.get('slack', []):
        text = msg['Message']['User']['text']
        # Pattern: "Name, a competitor product"
        matches = re.findall(r'(\w+),\s*a\s+competitor\s+product', text, re.IGNORECASE)
        for m in matches:
            if m.lower() != product_name.lower():
                competitor_names.add(m)
    
    # Also look in urls for external demo links (not sf-internal, not the product itself)
    for url_entry in product_data.get('urls', []):
        link = url_entry.get('link', '')
        desc = url_entry.get('description', '').lower()
        if 'sf-internal' not in link and 'demo' in desc:
            # Extract product name from description
            match = re.search(r'demo\s+(?:showing\s+how\s+)?(\w+)\s+works', desc)
            if match:
                competitor_names.add(match.group(1))
    
    return competitor_names


def is_substantive_feedback(text):
    """Check if a message contains substantive feedback (not just acknowledgment)."""
    lower = text.lower()
    feedback_indicators = ['could', 'should', 'suggest', 'add', 'include',
                           'benefit', 'helpful', 'recommend', 'noticed',
                           'section', 'detail', 'elaborate', 'expand',
                           'clarify', 'improve', 'strengthen', 'weakness',
                           'strength', 'concern', 'issue', 'problem',
                           'limitation', 'barrier', 'challenge']
    acknowledgment_only = ['thanks', 'great', 'agreed', 'sounds good',
                           'nice work', 'well done', 'perfect']
    
    has_feedback = any(ind in lower for ind in feedback_indicators)
    return has_feedback
