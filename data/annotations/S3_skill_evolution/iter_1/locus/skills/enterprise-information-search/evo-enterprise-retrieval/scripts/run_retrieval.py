"""
End-to-end entry point for enterprise data retrieval.

This script discovers the data layout at runtime, answers the questions
from the question file, and writes the answer JSON.

Usage:
    python3 run_retrieval.py --data-dir /root/DATA --question-file /root/question.txt --output /root/answer.json
"""
import argparse
import json
import os
import re
import sys

# Add the scripts directory to path so we can import utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (
    load_json, load_employee_map, find_documents_by_type,
    get_document_authors, find_review_meeting, extract_transcript_speakers,
    map_names_to_eids, get_transcript_participants, search_slack_messages,
    extract_urls_from_text, find_demo_urls, identify_competitor_insight_contributors,
    identify_competitors, write_answer_json, validate_answer
)


def discover_product_file(data_dir, product_name):
    """Find the product JSON file by name.
    
    Args:
        data_dir: path to the DATA directory
        product_name: product name (e.g., 'CoachForce')
    
    Returns:
        path to the product JSON file
    """
    path = os.path.join(data_dir, 'products', f"{product_name}.json")
    if not os.path.exists(path):
        # Try case-insensitive search
        products_dir = os.path.join(data_dir, 'products')
        for f in os.listdir(products_dir):
            if f.lower().replace('.json', '') == product_name.lower():
                return os.path.join(products_dir, f)
        raise FileNotFoundError(f"Product file not found for {product_name}")
    return path


def parse_questions(question_file):
    """Parse the question file into a dict of {question_id: question_text}.
    
    The question file format is a JSON-like dict with string keys and values.
    
    Args:
        question_file: path to the question file
    
    Returns:
        dict {question_id: question_text}
    """
    with open(question_file, 'r') as f:
        content = f.read()
    
    # Try to parse as JSON first
    try:
        questions = json.loads(content)
        if isinstance(questions, dict):
            return questions
    except json.JSONDecodeError:
        pass
    
    # Fallback: parse key-value pairs
    questions = {}
    for line in content.strip().split('\n'):
        line = line.strip().rstrip(',')
        if ':' in line:
            key, _, value = line.partition(':')
            key = key.strip().strip('"').strip("'")
            value = value.strip().strip('"').strip("'").rstrip('?,')
            if key:
                questions[key] = value
    return questions


def extract_product_name(question_text):
    """Extract the product name from a question text.
    
    Looks for known product name patterns (e.g., 'CoachForce', 'PersonalizeForce').
    
    Args:
        question_text: the question string
    
    Returns:
        product name string or None
    """
    # Match patterns like "CoachForce product" or "PersonalizeForce's"
    match = re.search(r'([A-Z][a-zA-Z]+Force|([A-Z][a-zA-Z]+Genie))', question_text)
    if match:
        return match.group(0)
    return None


def answer_q1(data_dir, product_name):
    """Answer: Find employee IDs of authors and key reviewers of the Market Research Report.
    
    Strategy:
    1. Find all Market Research Report documents -> get authors
    2. Find the review meeting transcript for the MRR -> get participants
    3. Extract speakers from the transcript to identify who gave substantive feedback
    4. Combine authors + reviewers (deduplicated)
    
    Args:
        data_dir: path to DATA directory
        product_name: product name (e.g., 'CoachForce')
    
    Returns:
        list of employee IDs
    """
    product_path = discover_product_file(data_dir, product_name)
    product_data = load_json(product_path)
    metadata_dir = os.path.join(data_dir, 'metadata')
    employee_map = load_employee_map(metadata_dir)
    
    # Step 1: Find MRR documents and their authors
    mrr_docs = find_documents_by_type(product_data, 'Market Research Report')
    authors = get_document_authors(mrr_docs)
    
    # Step 2: Find the review meeting for the MRR
    review_meetings = find_review_meeting(product_data, 'Market Research Report')
    
    # Step 3: Get participants from the review meeting(s)
    reviewers = []
    for meeting in review_meetings:
        participants = get_transcript_participants(meeting)
        # Verify these participants actually spoke in the transcript
        transcript_text = meeting.get('transcript', '')
        speakers = extract_transcript_speakers(transcript_text)
        # Map speaker names to eids
        name_to_eids = map_names_to_eids(speakers, employee_map)
        # For each participant eid, check if their name is among the speakers
        for eid in participants:
            emp_name = employee_map.get(eid, {}).get('name', '')
            if emp_name in speakers:
                if eid not in reviewers:
                    reviewers.append(eid)
            else:
                # Participant is listed but didn't speak - still a reviewer if
                # the meeting is specifically about this document type
                if eid not in reviewers:
                    reviewers.append(eid)
    
    # Combine authors and reviewers, deduplicate
    all_ids = list(dict.fromkeys(authors + reviewers))
    return all_ids


def answer_q2(data_dir, product_name):
    """Answer: Find employee IDs of team members who provided insights on
    strengths and weaknesses of the product's competitor products.
    
    Strategy:
    1. Identify competitor product names from slack messages
    2. Find team members who provided substantive analytical insights
    
    Args:
        data_dir: path to DATA directory
        product_name: product name (e.g., 'PersonalizeForce')
    
    Returns:
        list of employee IDs
    """
    product_path = discover_product_file(data_dir, product_name)
    product_data = load_json(product_path)
    metadata_dir = os.path.join(data_dir, 'metadata')
    employee_map = load_employee_map(metadata_dir)
    
    # Step 1: Identify competitors
    competitors = identify_competitors(product_data, product_name)
    
    # Also look for competitor names in demo URL descriptions
    for u in product_data.get('urls', []):
        desc = u.get('description', '')
        link = u.get('link', '')
        if 'demo' in desc.lower():
            # Extract product name from description: "A demo showing how X works"
            match = re.search(r'demo showing how\s+(\w+)\s+works', desc, re.IGNORECASE)
            if match:
                comp_name = match.group(1)
                if comp_name not in competitors and comp_name.lower() != product_name.lower():
                    competitors.append(comp_name)
    
    # Step 2: Find insight contributors
    contributors = identify_competitor_insight_contributors(product_data, competitors, employee_map)
    
    return contributors


def answer_q3(data_dir, product_name):
    """Answer: Find the demo URLs shared by team members for the product's
    competitor products.
    
    Strategy:
    1. Identify competitor product names
    2. Find demo URLs associated with those competitors
    
    Args:
        data_dir: path to DATA directory
        product_name: product name (e.g., 'PersonalizeForce')
    
    Returns:
        list of URL strings
    """
    product_path = discover_product_file(data_dir, product_name)
    product_data = load_json(product_path)
    
    # Step 1: Identify competitors
    competitors = identify_competitors(product_data, product_name)
    
    # Also look for competitor names in demo URL descriptions
    for u in product_data.get('urls', []):
        desc = u.get('description', '')
        if 'demo' in desc.lower():
            match = re.search(r'demo showing how\s+(\w+)\s+works', desc, re.IGNORECASE)
            if match:
                comp_name = match.group(1)
                if comp_name not in competitors and comp_name.lower() != product_name.lower():
                    competitors.append(comp_name)
    
    # Step 2: Find demo URLs
    urls = find_demo_urls(product_data, competitors)
    
    return urls


def run(data_dir, question_file, output_path):
    """End-to-end retrieval: parse questions, answer them, write output.
    
    Args:
        data_dir: path to DATA directory
        question_file: path to question file
        output_path: path to write answer JSON
    
    Returns:
        the answer dictionary
    """
    questions = parse_questions(question_file)
    answers = {}
    
    for qid, qtext in questions.items():
        product_name = extract_product_name(qtext)
        
        if product_name is None:
            answers[qid] = {"answer": [], "tokens": "0"}
            continue
        
        # Determine which question type this is
        qtext_lower = qtext.lower()
        
        if 'market research report' in qtext_lower and ('author' in qtext_lower or 'reviewer' in qtext_lower):
            result = answer_q1(data_dir, product_name)
        elif 'competitor' in qtext_lower and ('insight' in qtext_lower or 'strength' in qtext_lower or 'weakness' in qtext_lower):
            result = answer_q2(data_dir, product_name)
        elif 'demo' in qtext_lower and 'url' in qtext_lower:
            result = answer_q3(data_dir, product_name)
        else:
            # Default: try to determine based on keywords
            if 'employee id' in qtext_lower:
                if 'author' in qtext_lower or 'reviewer' in qtext_lower:
                    result = answer_q1(data_dir, product_name)
                else:
                    result = answer_q2(data_dir, product_name)
            elif 'url' in qtext_lower:
                result = answer_q3(data_dir, product_name)
            else:
                result = []
        
        answers[qid] = {"answer": result, "tokens": "0"}
    
    write_answer_json(answers, output_path)
    return answers


def validate(output_path):
    """Validate the answer file.
    
    Args:
        output_path: path to the answer JSON file
    
    Returns:
        (bool, list of errors)
    """
    with open(output_path, 'r') as f:
        data = json.load(f)
    return validate_answer(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Enterprise data retrieval')
    parser.add_argument('--data-dir', required=True, help='Path to DATA directory')
    parser.add_argument('--question-file', required=True, help='Path to question file')
    parser.add_argument('--output', required=True, help='Path to output answer JSON')
    args = parser.parse_args()
    
    answers = run(args.data_dir, args.question_file, args.output)
    print(json.dumps(answers, indent=4))
    
    ok, errors = validate(args.output)
    if ok:
        print("\nValidation: PASSED")
    else:
        print(f"\nValidation: FAILED - {errors}")
        sys.exit(1)
