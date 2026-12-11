"""Utility functions for enterprise data retrieval."""
import json
import os
import re
from collections import defaultdict


def load_product_data(data_dir, product_name):
    """Load product JSON data from the data directory."""
    path = os.path.join(data_dir, 'products', f'{product_name}.json')
    with open(path, 'r') as f:
        return json.load(f)


def load_employee_data(data_dir):
    """Load employee metadata from the data directory."""
    path = os.path.join(data_dir, 'metadata', 'employee.json')
    with open(path, 'r') as f:
        return json.load(f)


def find_documents_by_type(data, doc_type):
    """Find all documents of a given type in product data."""
    results = []
    for doc in data.get('documents', []):
        if doc.get('type', '').lower() == doc_type.lower():
            results.append(doc)
    return results


def find_slack_messages_by_keyword(data, keywords):
    """Search slack messages for keywords. Returns list of (user_id, text, channel, is_reply)."""
    results = []
    for msg in data.get('slack', []):
        m = msg.get('Message', {})
        user = m.get('User', {}).get('userId', '') if isinstance(m.get('User'), dict) else ''
        text = m.get('User', {}).get('text', '') if isinstance(m.get('User'), dict) else ''
        channel = msg.get('Channel', {}).get('name', '')
        if any(kw.lower() in text.lower() for kw in keywords):
            results.append((user, text, channel, False))
        for r in msg.get('ThreadReplies', []):
            if isinstance(r, dict):
                rt = r.get('text', '')
                ru = r.get('User', {}).get('userId', '') if isinstance(r.get('User'), dict) else ''
                if any(kw.lower() in rt.lower() for kw in keywords):
                    results.append((ru, rt, channel, True))
    return results


def find_meeting_transcripts_by_type(data, doc_type):
    """Find meeting transcripts by document type."""
    results = []
    for mt in data.get('meeting_transcripts', []):
        if mt.get('document_type', '').lower() == doc_type.lower():
            results.append(mt)
    return results


def parse_transcript_speakers(transcript):
    """Parse a meeting transcript to identify all speakers and their contributions."""
    speakers = defaultdict(list)
    lines = transcript.split('\n')
    current_speaker = None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # Check if line starts a new speaker (Name: format)
        match = re.match(r'^([A-Z][a-z]+ [A-Z][a-z]+):\s+(.*)', line)
        if match:
            current_speaker = match.group(1)
            speakers[current_speaker].append(match.group(2))
        elif current_speaker:
            speakers[current_speaker].append(line)
    return dict(speakers)


def find_demo_urls(data, product_name):
    """Find demo URLs in product data that are for competitor products (external URLs)."""
    demo_urls = []
    for u in data.get('urls', []):
        link = u.get('link', '')
        desc = u.get('description', '')
        # Filter for demo URLs that are external (not internal slack links)
        if '/demo' in link.lower() and 'sf-internal' not in link.lower():
            demo_urls.append({'link': link, 'description': desc})
    return demo_urls


def find_competitor_mentions(data, competitor_names):
    """Find all slack messages mentioning competitor products.
    Returns list of dicts with user_id, text, channel, competitor_mentioned."""
    results = []
    for msg in data.get('slack', []):
        m = msg.get('Message', {})
        user = m.get('User', {}).get('userId', '') if isinstance(m.get('User'), dict) else ''
        text = m.get('User', {}).get('text', '') if isinstance(m.get('User'), dict) else ''
        channel = msg.get('Channel', {}).get('name', '')
        for comp in competitor_names:
            if comp.lower() in text.lower():
                results.append({'user_id': user, 'text': text, 'channel': channel, 'competitor': comp, 'is_reply': False})
        for r in msg.get('ThreadReplies', []):
            if isinstance(r, dict):
                rt = r.get('text', '')
                ru = r.get('User', {}).get('userId', '') if isinstance(r.get('User'), dict) else ''
                for comp in competitor_names:
                    if comp.lower() in rt.lower():
                        results.append({'user_id': ru, 'text': rt, 'channel': channel, 'competitor': comp, 'is_reply': True})
    return results


def identify_insight_providers(mentions):
    """From competitor mentions, identify users who provided substantive insights
    (strengths, weaknesses, features, comparisons) vs just sharing links."""
    insight_keywords = ['strength', 'weakness', 'feature', 'compare', 'advantage', 'disadvantage',
                        'pros', 'cons', 'issue', 'problem', 'challenge', 'barrier', 'limitation',
                        'learning curve', 'accuracy', 'privacy', 'data collection', 'integration',
                        'setup cost', 'support', 'analytics', 'recommendation', 'personalization',
                        'segmentation', 'predictive', 'machine learning', 'A/B testing',
                        'real-time', 'user behavior', 'content', 'algorithm', 'dashboard',
                        'multi-channel', 'customizable', 'gaining traction', 'interesting features',
                        'insight', 'thought it would be useful', 'thought it would be good']
    link_keywords = ['demo available', 'take a look', 'check out', 'here is the demo']
    
    providers = set()
    for m in mentions:
        text_lower = m['text'].lower()
        # Check if this is a substantive insight (not just a link share)
        has_insight = any(kw in text_lower for kw in insight_keywords)
        is_link_share = any(kw in text_lower for kw in link_keywords) and not has_insight
        if has_insight and not is_link_share:
            providers.add(m['user_id'])
    return providers


def resolve_name_to_eid(employees, name):
    """Resolve a display name to employee ID(s)."""
    results = []
    for eid, emp in employees.items():
        if emp.get('name', '').lower() == name.lower():
            results.append(eid)
    return results


def get_participant_eids_from_transcript(transcript, participants_list):
    """Map speaker names in transcript to participant EIDs."""
    # The participants list is in the same order as the attendees line
    lines = transcript.split('\n')
    attendees_line = None
    for line in lines:
        if line.strip().startswith('Attendees'):
            continue
        if 'Attendees' in transcript[:transcript.find(line)+10]:
            pass
    # Find the attendees line (second line typically)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped and not stripped.startswith('Attendees') and ':' not in stripped and i < 5:
            attendees_line = stripped
            break
    
    if not attendees_line:
        return []
    
    names = [n.strip() for n in attendees_line.split(',')]
    # Map names to EIDs using the participants list order
    eid_map = {}
    for name, eid in zip(names, participants_list):
        eid_map[name] = eid
    return eid_map
