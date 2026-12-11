"""End-to-end entry point for enterprise data retrieval."""
import sys
import json
import os
import re

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (
    load_product_data, load_employee_data,
    find_documents_by_type, find_slack_messages_by_keyword,
    find_meeting_transcripts_by_type, parse_transcript_speakers,
    find_demo_urls, find_competitor_mentions, identify_insight_providers,
    resolve_name_to_eid, get_participant_eids_from_transcript
)


def answer_q1(data_dir, product_name, doc_type):
    """Find authors and key reviewers of a specific document type.
    
    Key reviewers are identified from meeting transcripts where they
    provided substantive feedback on the document.
    """
    data = load_product_data(data_dir, product_name)
    employees = load_employee_data(data_dir)
    
    # Find documents of the specified type
    docs = find_documents_by_type(data, doc_type)
    if not docs:
        return []
    
    # Get unique authors
    authors = set()
    for doc in docs:
        author = doc.get('author', '')
        if author:
            authors.add(author)
    
    # Find meeting transcripts for this document type
    transcripts = find_meeting_transcripts_by_type(data, doc_type)
    
    # Identify key reviewers from meeting transcripts
    reviewers = set()
    for mt in transcripts:
        transcript = mt.get('transcript', '')
        participants = mt.get('participants', [])
        
        # Parse speakers from transcript
        speakers = parse_transcript_speakers(transcript)
        
        # Map speaker names to EIDs
        eid_map = get_participant_eids_from_transcript(transcript, participants)
        
        for speaker_name, contributions in speakers.items():
            # Find the speaker's contributions
            full_text = ' '.join(contributions).lower()
            # Check if they provided substantive feedback (not just acknowledging)
            has_feedback = any(kw in full_text for kw in [
                'i think', 'i agree', 'i see', 'it might be', 'can we', 'could we',
                'suggest', 'recommend', 'consider', 'worth', 'benefit', 'helpful',
                'elaborate', 'include', 'add', 'expand', 'clarify', 'highlight',
                'detail', 'example', 'data', 'concern', 'issue', 'point',
                'agree with', 'i want', 'let\'s', 'maybe', 'perhaps',
                'it could', 'it would', 'consider mentioning', 'might be helpful',
                'it might be beneficial', 'i see your point', 'adding'
            ])
            if has_feedback and speaker_name in eid_map:
                reviewers.add(eid_map[speaker_name])
    
    # Combine authors and reviewers
    all_ids = list(authors | reviewers)
    # Sort for consistency
    all_ids.sort()
    return all_ids


def answer_q2(data_dir, product_name):
    """Find team members who provided insights on competitor product strengths/weaknesses."""
    data = load_product_data(data_dir, product_name)
    employees = load_employee_data(data_dir)
    
    # First, find competitor names from demo URLs (external URLs with /demo)
    demo_urls = find_demo_urls(data, product_name)
    competitor_names = []
    for u in demo_urls:
        link = u['link']
        # Extract domain name as potential competitor name
        domain = link.split('//')[1].split('/')[0].split('.')[0] if '//' in link else ''
        if domain:
            competitor_names.append(domain)
    
    # Find all mentions of competitors
    all_mentions = find_competitor_mentions(data, competitor_names) if competitor_names else []
    
    # Identify insight providers - only those who provided substantive analysis
    # Exclude: mere acknowledgments ("thanks for the insights", "good points")
    # Include: those who described features, strengths, weaknesses, comparisons
    providers = set()
    for m in all_mentions:
        text = m['text']
        text_lower = text.lower()
        user_id = m['user_id']
        
        # Skip if user is slack_admin_bot
        if 'admin' in user_id.lower() or 'bot' in user_id.lower():
            continue
        
        # Check for substantive insight patterns
        # Strong indicators of providing insights:
        has_insight = False
        
        # Pattern: describing features/capabilities
        if any(p in text_lower for p in [
            'it offers', 'it has', 'it provides', 'it uses', 'it allows',
            'it seems they', 'they struggle', 'they offer', 'they use',
            'they do', 'they require', 'they also', 'their extensive',
            'their dependency', 'their data', 'it requires', 'it has a',
            'it seems like there are', 'one of the main',
            'it\'s an ai-powered', 'it\'s a competitor',
            'a competitor product that', 'a competitor product with',
            'thought it would be useful to discuss',
            'thought it would be good to discuss',
            'thought it would be good to share',
            'i was reading about', 'i was looking at',
            'it\'s pretty advanced', 'sounds pretty',
            'has some interesting features', 'has some notable',
            'gaining traction', 'it\'s worth noting',
            'in terms of', 'on the other hand',
            'the main issue', 'the main challenge',
            'struggles with', 'has limited', 'has a high',
            'requires significant', 'can be challenging',
            'steep learning curve', 'limited support',
            'potential privacy concerns', 'privacy concerns',
            'complex integration', 'high initial setup',
            'data collection', 'transparency',
            'accuracy', 'inconsistencies',
            'real-time updates', 'language support',
            'third-party data', 'reliable sources',
            'machine learning', 'predictive analytics',
            'user behavior', 'content personalization',
            'a/b testing', 'analytics dashboard',
            'multi-channel', 'customizable algorithms',
            'recommendation engine', 'user journey',
            'segmentation', 'targeted marketing',
            'interaction data', 'touchpoints',
            'user preferences', 'engagement and conversion',
            'behavioral data', 'demographics',
            'user segments', 'marketing campaigns',
            'content and recommendations',
            'past interactions', 'conversion rates',
            'real-time user behavior',
            'crm and marketing', 'seamlessly with existing',
            'forecast user preferences',
            'adapt to changing user',
            'social media', 'enhanced insights',
            'optimizing personalization',
            'personalization strategies',
            'user journey mapping',
            'dynamic content',
            'automated system', 'manual intervention',
            'niche industries', 'smaller businesses',
            'tailored solutions', 'adequate support',
            'deal-breaker', 'substantial amount of data',
            'just starting out', 'limited data',
            'erode trust', 'handles data',
            'users are increasingly concerned',
            'new or infrequent users',
            'precise recommendations',
            'unreliable or change',
            'directly impacts',
            'familiar with ai technologies',
            'barrier to entry', 'new users',
            'ai needs more data',
            'not always available',
        ]):
            has_insight = True
        
        # Exclude: mere acknowledgments or link sharing
        is_acknowledgment = any(p in text_lower for p in [
            'thanks for the insights', 'thank you for the insights',
            'good points', 'great points', 'well said',
            'i appreciate', 'thanks for sharing',
        ])
        is_link_only = ('demo available' in text_lower or 'take a look' in text_lower) and not has_insight
        
        if has_insight and not is_acknowledgment and not is_link_only:
            providers.add(user_id)
    
    return sorted(list(providers))


def answer_q3(data_dir, product_name):
    """Find demo URLs shared for competitor products."""
    data = load_product_data(data_dir, product_name)
    
    demo_urls = find_demo_urls(data, product_name)
    return [u['link'] for u in demo_urls]


def parse_question_type(question_text):
    """Parse a question to determine its type and parameters."""
    q_lower = question_text.lower()
    
    if 'demo urls' in q_lower or 'demo url' in q_lower:
        # Q3: Find demo URLs
        match = re.search(r"for (\w+)'s competitor", question_text, re.IGNORECASE)
        product = match.group(1) if match else None
        return ('q3', product, None)
    
    if 'authors and key reviewers' in q_lower or 'author' in q_lower and 'reviewer' in q_lower:
        # Q1: Find authors and reviewers
        match = re.search(r'for the (\w+) product', question_text, re.IGNORECASE)
        product = match.group(1) if match else None
        # Extract document type - look for known document types
        doc_types = ['Market Research Report', 'Product Vision Document', 'Product Requirements Document',
                     'Technical Specifications Document', 'System Design Document']
        doc_type = None
        for dt in doc_types:
            if dt.lower() in q_lower:
                doc_type = dt
                break
        return ('q1', product, doc_type)
    
    if 'insights' in q_lower and 'competitor' in q_lower:
        # Q2: Find insight providers
        match = re.search(r"of (\w+)'s competitor", question_text, re.IGNORECASE)
        product = match.group(1) if match else None
        return ('q2', product, None)
    
    return ('unknown', None, None)


def run_all(data_dir, questions):
    """Run all retrieval questions and return answers."""
    answers = {}
    
    for qid, question in questions.items():
        qtype, product, doc_type = parse_question_type(question)
        
        if qtype == 'q1' and product and doc_type:
            answers[qid] = answer_q1(data_dir, product, doc_type)
        elif qtype == 'q2' and product:
            answers[qid] = answer_q2(data_dir, product)
        elif qtype == 'q3' and product:
            answers[qid] = answer_q3(data_dir, product)
        else:
            print(f"Warning: Could not parse question {qid}: {question}")
            answers[qid] = []
    
    return answers


def validate_output(output_path):
    """Validate the output file format."""
    with open(output_path, 'r') as f:
        data = json.load(f)
    
    errors = []
    for qid, qdata in data.items():
        if not isinstance(qdata, dict):
            errors.append(f"{qid}: expected dict, got {type(qdata)}")
            continue
        if 'answer' not in qdata:
            errors.append(f"{qid}: missing 'answer' key")
        elif not isinstance(qdata['answer'], list):
            errors.append(f"{qid}: 'answer' should be a list, got {type(qdata['answer'])}")
        if 'tokens' not in qdata:
            errors.append(f"{qid}: missing 'tokens' key")
    
    if errors:
        print("Validation errors:")
        for e in errors:
            print(f"  - {e}")
        return False
    print("Validation passed!")
    return True


if __name__ == '__main__':
    data_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/DATA'
    question_file = sys.argv[2] if len(sys.argv) > 2 else '/root/question.txt'
    output_file = sys.argv[3] if len(sys.argv) > 3 else '/root/answer.json'
    
    # Parse questions
    with open(question_file, 'r') as f:
        qtext = f.read()
    
    # Parse the question format
    questions = {}
    for match in re.finditer(r'"(q\d+)":\s*(.+?)(?=,\s*"q\d+"|\s*\})', qtext, re.DOTALL):
        qid = match.group(1)
        qtext_val = match.group(2).strip().rstrip(',')
        questions[qid] = qtext_val
    
    if not questions:
        lines = qtext.strip().split('\n')
        for line in lines:
            line = line.strip().rstrip(',')
            m = re.match(r'"(q\d+)":\s*(.+)', line)
            if m:
                questions[m.group(1)] = m.group(2).strip()
    
    print(f"Parsed questions: {list(questions.keys())}")
    for qid, q in questions.items():
        print(f"  {qid}: {q}")
    
    # Run retrieval
    answers = run_all(data_dir, questions)
    
    # Build output
    output = {}
    for qid, answer in answers.items():
        output[qid] = {
            'answer': answer,
            'tokens': '0'
        }
    
    # Write output
    with open(output_file, 'w') as f:
        json.dump(output, f, indent=4)
    
    print(f"\nOutput written to {output_file}")
    print(json.dumps(output, indent=4))
    
    # Validate
    validate_output(output_file)
