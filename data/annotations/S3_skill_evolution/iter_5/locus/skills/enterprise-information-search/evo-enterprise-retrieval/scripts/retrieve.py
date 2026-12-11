"""End-to-end retrieval entry point for enterprise data questions."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (
    load_json, build_employee_index, find_author, find_reviewers_from_meeting,
    find_competitor_discussions,
    find_competitor_demo_urls, discover_competitor_names
)


def find_slack_reviewers_for_doc(product_data, doc_type, author_eid):
    """Find reviewers from slack who provided substantive feedback on a specific document.
    
    Strategy: Find the message where the document is shared (by the author),
    then identify all non-author users who provided substantive feedback
    about the document before the author shares the updated version.
    """
    reviewers = set()
    
    doc_type_lower = doc_type.lower()
    doc_type_normalized = doc_type_lower.replace(' ', '_')
    
    all_msgs = []
    for msg in product_data.get('slack', []):
        all_msgs.append({
            'user': msg['Message']['User']['userId'],
            'text': msg['Message']['User']['text'],
            'ts': msg['Message']['User']['timestamp'],
            'channel': msg['Channel']['name'],
        })
    
    # Find the document-sharing message (author shares the doc link)
    share_idx = -1
    for i, m in enumerate(all_msgs):
        if m['user'] == author_eid:
            lower = m['text'].lower()
            if ('shared' in lower or 'here is' in lower or "i've shared" in lower) and \
               (doc_type_normalized in lower or doc_type_lower in lower or 'report' in lower):
                share_idx = i
                break
    
    if share_idx == -1:
        for i, m in enumerate(all_msgs):
            if m['user'] == author_eid:
                lower = m['text'].lower()
                if doc_type_normalized in lower or doc_type_lower in lower:
                    share_idx = i
                    break
    
    if share_idx == -1:
        return reviewers
    
    share_channel = all_msgs[share_idx]['channel']
    
    # Find the end of the review window:
    # End when the author shares the updated/final version of the SAME document type
    end_idx = len(all_msgs)
    for i in range(share_idx + 1, len(all_msgs)):
        m = all_msgs[i]
        if m['channel'] != share_channel:
            continue
        if m['user'] != author_eid:
            continue
        lower = m['text'].lower()
        # Author sharing updated/final version of the same doc type
        if ('updated' in lower or 'final' in lower or 'here is' in lower) and \
           (doc_type_normalized in lower or doc_type_lower in lower or 'report' in lower):
            end_idx = i
            break
    
    # If no updated version found, end at next document sharing by anyone
    if end_idx == len(all_msgs):
        for i in range(share_idx + 1, len(all_msgs)):
            m = all_msgs[i]
            if m['channel'] != share_channel:
                continue
            lower = m['text'].lower()
            if ('shared' in lower or "i've shared" in lower) and \
               ('document' in lower or 'report' in lower or 'specification' in lower):
                if doc_type_normalized not in lower:
                    end_idx = i
                    break
    
    # Collect feedback from non-author users in the window
    # Require strong feedback indicators: specific section references or detailed suggestions
    for i in range(share_idx + 1, end_idx):
        m = all_msgs[i]
        if m['channel'] != share_channel:
            continue
        if m['user'] == author_eid:
            continue
        if m['user'] == 'slack_admin_bot':
            continue
        
        text = m['text']
        lower = text.lower()
        
        # Strong feedback: references specific document sections
        section_pattern = r"['\"]\s*\w[\w\s]*\s*['\"]\s*section"
        has_section_ref = bool(re.search(section_pattern, lower))
        
        # Or detailed suggestions with multiple feedback words
        strong_feedback_words = ['section', 'could benefit', 'could use', 'might be helpful',
                                  'it would be beneficial', 'i noticed', 'one thing',
                                  'specifically', 'for instance', 'perhaps', 'maybe some',
                                  'i think the', 'i agree with']
        strong_count = sum(1 for w in strong_feedback_words if w in lower)
        
        # Or references to specific content areas of the document
        content_areas = ['executive summary', 'market overview', 'target audience',
                         'competitive analysis', 'product features', 'market opportunities',
                         'challenges and risks', 'conclusion', 'product differentiation',
                         'growth opportunities', 'user training', 'security section',
                         'system architecture', 'technology stack', 'international expansion']
        has_content_ref = any(ca in lower for ca in content_areas)
        
        is_substantive = has_section_ref or strong_count >= 2 or has_content_ref
        
        if is_substantive:
            reviewers.add(m['user'])
    
    return reviewers


def find_competitor_insight_providers(product_data, competitor_names):
    """Find team members who provided substantive insights on competitor products.
    
    A person is an insight provider if they:
    1. Introduced/discussed a competitor product's features, strengths, or weaknesses
    2. Provided analytical feedback about the competitor
    
    They are NOT an insight provider if they only:
    - Acknowledged/thanked someone else's insights
    - Shared a demo URL
    - Made brief agreement without adding substance
    """
    insight_providers = set()
    
    for msg in product_data.get('slack', []):
        user = msg['Message']['User']['userId']
        text = msg['Message']['User']['text']
        lower = text.lower()
        
        if user == 'slack_admin_bot':
            continue
        
        mentions_competitor = any(c.lower() in lower for c in competitor_names)
        if not mentions_competitor:
            continue
        
        # Exclude demo URL sharing messages
        if 'demo available here' in lower or 'demo available at' in lower:
            continue
        
        # Strong insight indicators
        strong_indicators = [
            'i was reading about', 'thought it would be useful to discuss',
            'thought it would be good to discuss', 'a competitor product',
            'gaining traction', 'interesting features', 'its weaknesses',
            'its strengths', 'discuss its strengths and weaknesses',
            'struggle with', 'limited', 'barrier', 'concern', 'issue',
            'high initial', 'complex integration', 'steep learning curve',
            'privacy concern', 'data collection', 'accuracy', 'dependency',
            'real-time updates', 'language support', 'transparency',
            'reliance on data quality', 'niche platform', 'third-party data',
            'a/b testing', 'machine learning', 'recommendation engine',
            'dynamic content', 'user journey', 'predictive analytics',
            'segmentation', 'personalization strategies', 'customizable',
            'multi-channel', 'analytics dashboard', 'conversion rates'
        ]
        
        has_strong = any(ind in lower for ind in strong_indicators)
        
        if has_strong:
            # Additional check: make sure it's not just an acknowledgment
            # that happens to contain a strong word incidentally
            ack_patterns = ['thanks for the insights', 'thanks for sharing']
            is_pure_ack = any(ap in lower for ap in ack_patterns) and len(text) < 250
            
            if not is_pure_ack:
                insight_providers.add(user)
    
    return insight_providers


def answer_q1_author_and_reviewers(data_dir, product_name, doc_type="Market Research Report"):
    """Find author and key reviewers of a document type for a product."""
    product_path = os.path.join(data_dir, 'products', f'{product_name}.json')
    employee_path = os.path.join(data_dir, 'metadata', 'employee.json')
    
    product_data = load_json(product_path)
    employee_data = load_json(employee_path)
    
    authors = find_author(product_data, doc_type)
    author_eid = list(authors)[0] if authors else None
    
    meeting_reviewers = set()
    if author_eid:
        meeting_reviewers = find_reviewers_from_meeting(product_data, doc_type, author_eid)
    
    slack_reviewers = set()
    if author_eid:
        slack_reviewers = find_slack_reviewers_for_doc(product_data, doc_type, author_eid)
    
    answer = [author_eid] if author_eid else []
    for eid in sorted(meeting_reviewers | slack_reviewers):
        if eid not in answer:
            answer.append(eid)
    
    return answer


def answer_q2_competitor_insights(data_dir, product_name):
    """Find team members who provided insights on competitor products' strengths and weaknesses."""
    product_path = os.path.join(data_dir, 'products', f'{product_name}.json')
    
    product_data = load_json(product_path)
    competitors = discover_competitor_names(product_data, product_name)
    insight_providers = find_competitor_insight_providers(product_data, competitors)
    
    return sorted(insight_providers)


def answer_q3_competitor_demo_urls(data_dir, product_name):
    """Find demo URLs for competitor products."""
    product_path = os.path.join(data_dir, 'products', f'{product_name}.json')
    
    product_data = load_json(product_path)
    competitors = discover_competitor_names(product_data, product_name)
    demo_urls = find_competitor_demo_urls(product_data, competitors)
    
    return sorted(demo_urls)


def run_retrieval(data_dir, output_path):
    """Run all retrieval questions and write answers to output file."""
    q1_answer = answer_q1_author_and_reviewers(data_dir, 'CoachForce', 'Market Research Report')
    q2_answer = answer_q2_competitor_insights(data_dir, 'PersonalizeForce')
    q3_answer = answer_q3_competitor_demo_urls(data_dir, 'PersonalizeForce')
    
    result = {
        "q1": {"answer": q1_answer, "tokens": "0"},
        "q2": {"answer": q2_answer, "tokens": "0"},
        "q3": {"answer": q3_answer, "tokens": "0"}
    }
    
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=4)
    
    print(f"Results written to {output_path}")
    print(json.dumps(result, indent=4))
    return result


def validate_output(output_path, data_dir):
    """Validate the output file structure and content."""
    with open(output_path) as f:
        data = json.load(f)
    
    errors = []
    
    for q in ['q1', 'q2', 'q3']:
        if q not in data:
            errors.append(f"Missing question {q}")
            continue
        if 'answer' not in data[q]:
            errors.append(f"{q} missing 'answer' field")
            continue
        if not isinstance(data[q]['answer'], list):
            errors.append(f"{q} answer is not a list")
            continue
        if len(data[q]['answer']) == 0:
            errors.append(f"{q} answer is empty")
    
    if 'q1' in data and isinstance(data['q1'].get('answer'), list):
        for item in data['q1']['answer']:
            if not isinstance(item, str) or not item.startswith('eid_'):
                errors.append(f"q1 answer item '{item}' is not a valid EID")
    
    if 'q2' in data and isinstance(data['q2'].get('answer'), list):
        for item in data['q2']['answer']:
            if not isinstance(item, str) or not item.startswith('eid_'):
                errors.append(f"q2 answer item '{item}' is not a valid EID")
    
    if 'q3' in data and isinstance(data['q3'].get('answer'), list):
        for item in data['q3']['answer']:
            if not isinstance(item, str) or not item.startswith('http'):
                errors.append(f"q3 answer item '{item}' is not a valid URL")
    
    if errors:
        print("VALIDATION ERRORS:")
        for e in errors:
            print(f"  - {e}")
        return False
    
    print("VALIDATION PASSED")
    return True


if __name__ == '__main__':
    data_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/DATA'
    output_path = sys.argv[2] if len(sys.argv) > 2 else '/root/answer.json'
    
    result = run_retrieval(data_dir, output_path)
    validate_output(output_path, data_dir)
