---
name: evo-enterprise-retrieval
description: "Retrieve information from enterprise data exports (Slack messages, documents, meeting transcripts, URLs, PRs). Use when answering questions about document authors/reviewers, competitor insights, demo URLs, or any entity/relation lookup over heterogeneous enterprise data files. Triggers on tasks involving /root/DATA, question files, and answer.json output." 
---

# Enterprise Data Retrieval

Retrieve structured answers from enterprise data exports. The data is organized as:
- `metadata/employee.json`: dict keyed by employee_id with name, role, location, org
- `products/<Product>.json`: dict with keys `slack`, `documents`, `meeting_transcripts`, `meeting_chats`, `urls`, `prs`

## Key Concepts

- **Authorship**: Document `author` field holds the employee_id of the author
- **Review**: Meeting transcripts have `document_type` matching the doc type, `participants` (list of eids), and `transcript` text with speaker names
- **Competitors**: External product names mentioned in Slack messages with phrases like "competitor product"
- **Insights**: Slack messages containing analytical content about competitors (not mere acknowledgements)
- **Demo URLs**: URLs in the `urls` category or shared in Slack messages, associated with competitor products

## Workflow

1. Parse the question file to get question IDs and text
2. Extract the product name from each question
3. Determine the question type (author/reviewer, competitor insights, demo URLs)
4. Use the appropriate retrieval function
5. Write answers to the output JSON

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')

from run_retrieval import run, validate

# End-to-end: parse questions, answer, write output
answers = run(
    data_dir='/root/DATA',
    question_file='/root/question.txt',
    output_path='/root/answer.json'
)

# Validate the output
ok, errors = validate('/root/answer.json')
if ok:
    print("Validation passed")
else:
    print(f"Validation failed: {errors}")
```

## Utility Functions

All functions are in `scripts/utils.py`:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')

from utils import (
    load_json, load_employee_map,
    find_documents_by_type, get_document_authors,
    find_review_meeting, extract_transcript_speakers,
    map_names_to_eids, get_transcript_participants,
    search_slack_messages, extract_urls_from_text,
    find_demo_urls, identify_competitor_insight_contributors,
    identify_competitors, write_answer_json, validate_answer
)
```

### Document Retrieval

- `find_documents_by_type(product_data, doc_type)`: Find documents by type (e.g., "Market Research Report")
- `get_document_authors(docs)`: Extract unique author eids from documents
- `find_review_meeting(product_data, doc_type)`: Find meeting transcripts reviewing a doc type

### Transcript Analysis

- `extract_transcript_speakers(transcript_text)`: Get set of speaker names from transcript
- `map_names_to_eids(names, employee_map)`: Map names to employee IDs
- `get_transcript_participants(transcript)`: Get participant eids from transcript record

### Slack Search

- `search_slack_messages(product_data, keywords)`: Find messages containing keywords
- `extract_urls_from_text(text)`: Extract URLs from text

### Competitor Analysis

- `identify_competitors(product_data, product_name)`: Find competitor product names
- `identify_competitor_insight_contributors(product_data, competitor_names, employee_map)`: Find team members with substantive insights
- `find_demo_urls(product_data, competitor_names)`: Find demo URLs for competitors

### Output

- `write_answer_json(answers, output_path)`: Write answer dict to JSON
- `validate_answer(answer_dict)`: Validate answer structure

## Answer Format

```json
{
    "q1": {"answer": ["eid_xxx", "eid_yyy"], "tokens": "0"},
    "q2": {"answer": ["eid_abc"], "tokens": "0"},
    "q3": {"answer": ["https://example.com/demo"], "tokens": "0"}
}
```

- Always use lists, even for single items
- Employee IDs are strings like "eid_XXXXXXXX"
- URLs are full strings

## Important Notes

- Employee names can be ambiguous (multiple people with same name) — use eids when possible
- Meeting transcript `participants` field contains eids; `transcript` text uses display names
- Competitor insights require substantive analytical content, not mere acknowledgements
- Demo URLs for competitors are distinct from the product's own demo URLs
- The `urls` category in product data contains both internal and external URLs
