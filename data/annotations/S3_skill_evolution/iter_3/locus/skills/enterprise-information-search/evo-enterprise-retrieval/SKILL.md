---
name: evo-enterprise-retrieval
description: "Retrieve information from enterprise data (slack messages, documents, meeting transcripts, URLs, PRs) to answer questions about product teams, document authors/reviewers, competitor analysis, and shared resources. Use when asked to find employee IDs, demo URLs, or team member contributions from structured enterprise exports." 
---

# Enterprise Data Retrieval

## When to use
- Finding authors and reviewers of specific document types (Market Research Report, PRD, etc.)
- Finding team members who provided insights on competitor products
- Finding demo URLs or shared resources for specific products
- Any question requiring cross-referencing employee metadata with product activity data

## Data Structure

The data directory contains:
- `products/{ProductName}.json` - Product activity data with keys: `slack`, `documents`, `meeting_transcripts`, `meeting_chats`, `urls`, `prs`
- `metadata/employee.json` - Employee records keyed by `eid_XXXXXXXX` with fields: `employee_id`, `name`, `role`, `location`, `org`
- `metadata/salesforce_team.json` - Team hierarchy data

### Key schemas:
- **Slack messages**: `{Channel: {name, channelID}, Message: {User: {userId, timestamp, text, utterranceID}, Reactions: []}, ThreadReplies: [{text, User: {userId}}], id}`
- **Documents**: `{content, date, author (eid), document_link, type, id}`
- **Meeting transcripts**: `{transcript, date, document_type, participants (list of eids), id}`
- **URLs**: `{link, description, id}`

## Workflow

### Step 1: Load data
```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')
from utils import load_product_data, load_employee_data

data = load_product_data('/root/DATA', 'CoachForce')
employees = load_employee_data('/root/DATA')
```

### Step 2: Answer question type

#### Q1: Find authors and key reviewers of a document type
```python
from run_retrieval import answer_q1
answer = answer_q1('/root/DATA', 'CoachForce', 'Market Research Report')
```

Key reviewers are identified from meeting transcripts matching the document type. 
A participant is a "key reviewer" if they provided substantive feedback (suggestions, 
questions, critiques) in the transcript - not just attendance or acknowledgment.

#### Q2: Find team members who provided competitor insights
```python
from run_retrieval import answer_q2
answer = answer_q2('/root/DATA', 'PersonalizeForce')
```

Competitor names are derived from external demo URLs in the `urls` section. 
Team members who provided substantive insights (strengths, weaknesses, feature analysis) 
are identified, excluding those who only shared demo links.

#### Q3: Find demo URLs for competitor products
```python
from run_retrieval import answer_q3
answer = answer_q3('/root/DATA', 'PersonalizeForce')
```

Demo URLs are external URLs (not internal `sf-internal` links) containing `/demo` in the path.

### Step 3: Run end-to-end
```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')
from run_retrieval import run_all, validate_output

questions = {
    "q1": "Find employee IDs of the authors and key reviewers of the Market Research Report for the CoachForce product?",
    "q2": "Find employee IDs of team members who provided insights on the strengths and weaknesses of PersonalizeForce's competitor products?",
    "q3": "Find the demo URLs shared by team members for PersonalizeForce's competitor products?"
}

answers = run_all('/root/DATA', questions)

# Write output
import json
output = {}
for qid, answer in answers.items():
    output[qid] = {'answer': answer, 'tokens': '0'}

with open('/root/answer.json', 'w') as f:
    json.dump(output, f, indent=4)

validate_output('/root/answer.json')
```

## Key Principles

1. **Author vs Reviewer**: The document `author` field gives the author. Reviewers come from meeting transcripts where they provided substantive feedback.
2. **Insight vs Link-sharing**: A person who only says "@here take a look at X—demo available here [url]" is NOT providing insights. A person who discusses strengths, weaknesses, features, or comparisons IS providing insights.
3. **External vs Internal URLs**: Demo URLs for competitors are external (e.g., `https://personaai.com/demo`). Internal URLs (`sf-internal.slack.com`) are for the product's own demos.
4. **Name to EID mapping**: Meeting transcripts use display names. The `participants` list in the same order as the `Attendees` line in the transcript maps names to EIDs.
5. **Deduplication**: Use sets to avoid duplicate EIDs. Sort for consistent output.
