---
name: evo-enterprise-retrieval
description: "Retrieve information from enterprise data exports (Slack messages, documents, meeting transcripts, URLs) to answer questions about authors, reviewers, competitor insights, and demo URLs. Use when asked to find employee IDs, document authors/reviewers, competitor product discussions, or demo URLs from structured enterprise JSON data."  
---

# Enterprise Data Retrieval

## Overview

This skill retrieves specific information from enterprise data exports stored as JSON files. The data typically includes:
- **metadata/**: employee.json (eid -> name/role mapping), team hierarchy, customer data
- **products/**: Per-product JSON files containing slack messages, documents, meeting transcripts, URLs, and PRs

## Data Schema

Each product JSON has these top-level keys:
- `slack`: Array of {Channel: {name, channelID}, Message: {User: {userId, timestamp, text}, Reactions}, ThreadReplies, id}
- `documents`: Array of {content, date, author (eid), document_link, type, id}
- `meeting_transcripts`: Array of {transcript, date, document_type, participants (list of eids), id}
- `urls`: Array of {link, description, id}
- `prs`: Array of PR records

Employee IDs follow the pattern `eid_<hex>`.

## Key Retrieval Patterns

### Finding Document Authors and Reviewers

1. **Author**: Extract from `documents[].author` where `type` matches the requested document type
2. **Meeting reviewers**: Find `meeting_transcripts` where `document_type` matches. Participants (excluding author) who spoke in the transcript are reviewers
3. **Slack reviewers**: Find the message where the author shares the document link. Then identify non-author users who provided substantive feedback (referencing specific sections, making detailed suggestions) before the author shares the updated version

### Finding Competitor Insights

1. **Discover competitors**: Search slack messages for patterns like `"X, a competitor product"` and external demo URLs in the `urls` section
2. **Find insight providers**: Search slack messages mentioning competitor names. Filter for substantive insights (discussing features, strengths, weaknesses) vs. mere acknowledgments or demo URL sharing

### Finding Competitor Demo URLs

1. Check the `urls` section for external (non-sf-internal) demo links associated with competitor product names
2. Check slack messages for shared demo links of competitor products

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')

from retrieve import run_retrieval, validate_output

# Run all retrieval questions
result = run_retrieval('/root/DATA', '/root/answer.json')

# Validate the output
validate_output('/root/answer.json', '/root/DATA')
```

### Individual Question Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')

from retrieve import (
    answer_q1_author_and_reviewers,
    answer_q2_competitor_insights,
    answer_q3_competitor_demo_urls
)

# Q1: Find author and reviewers of a document type
authors_reviewers = answer_q1_author_and_reviewers(
    '/root/DATA', 'CoachForce', 'Market Research Report'
)

# Q2: Find team members who provided competitor insights
insight_providers = answer_q2_competitor_insights('/root/DATA', 'PersonalizeForce')

# Q3: Find competitor demo URLs
demo_urls = answer_q3_competitor_demo_urls('/root/DATA', 'PersonalizeForce')
```

### Utility Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')

from utils import (
    load_json,
    build_employee_index,
    find_author,
    find_reviewers_from_meeting,
    find_competitor_discussions,
    find_competitor_demo_urls,
    discover_competitor_names,
    is_substantive_feedback
)

# Load data
product_data = load_json('/root/DATA/products/CoachForce.json')
employee_data = load_json('/root/DATA/metadata/employee.json')

# Build employee index
eid_to_name, eid_to_info = build_employee_index(employee_data)

# Find document authors
authors = find_author(product_data, 'Market Research Report')

# Discover competitor names from product data
competitors = discover_competitor_names(product_data, 'CoachForce')
```

## Output Format

The answer file must be a JSON dict:
```json
{
    "q1": {"answer": ["eid_xxx", ...], "tokens": "0"},
    "q2": {"answer": ["eid_xxx", ...], "tokens": "0"},
    "q3": {"answer": ["https://...", ...], "tokens": "0"}
}
```

All answers are lists (even for single items). EIDs are strings starting with `eid_`. URLs are full HTTP/HTTPS strings.

## Important Distinctions

- **Author** vs **Reviewer**: Author created the document (from metadata). Reviewers provided feedback (from meetings/slack)
- **Insight provider** vs **Acknowledger**: Insight providers discuss features/strengths/weaknesses. Acknowledgers just say "thanks" or "agreed"
- **Competitor demo** vs **Own product demo**: Competitor demos are external URLs. Own product demos are on sf-internal domains
- **Substantive feedback** vs **General discussion**: Substantive feedback references specific document sections or makes detailed suggestions
