---
name: evo-enterprise-retrieval
description: Retrieve answers to enterprise-data questions over a data root of products/*.json (slack, documents, meeting_transcripts, urls, prs) plus metadata (employee.json, salesforce_team.json). Use when asked to find document authors or reviewers, team members who provided competitor-product insights, or shared demo URLs, and to write a JSON answer file with per-question token logs. Handles ambiguous display names via the authoritative roster and explicit author or mention metadata.
---

# Enterprise Data Retrieval

Retrieves answers over a heterogeneous enterprise export. Each product file
has sections: `slack`, `documents`, `meeting_transcripts`, `meeting_chats`,
`urls`, `prs`. Metadata lives in `metadata/employee.json` (eid -> person) and
`metadata/salesforce_team.json` (authoritative org tree).

## Key principles
- **Schema discovery first**: derive codenames, field names, and doc types from
  the data at runtime; do not assume a fixed layout.
- **Identity resolution**: the global employee table has many duplicate names.
  Resolve display names only through the authoritative roster
  (`salesforce_team.json`); prefer explicit `author` fields and `@eid_...`
  mentions over free-text names. Never silently merge duplicate names.
- **Authorship vs review vs insight**: the `author` field is explicit
  authorship. A person who merely attended a meeting or was near a link is not
  a reviewer. For an authors/reviewers question the answer is the document
  `author` field PLUS the key reviewers. Key reviewers are the named speakers
  in the review meeting (the transcript that solicits feedback on that
  document type), excluding the author. Because display names are ambiguous
  in the global directory, names are resolved against the product team
  roster (`product_team_roster` = people who actually posted in that product
  slack channels; @-mentions are NOT added, as they are often cross-
  references that introduce ambiguity). `find_key_reviewers` returns only
  names that resolve to exactly one team member, to avoid ambiguity-driven
  over-inclusion (a name with several candidates is dropped rather than
  guessing). q1 = author eids union key-reviewer eids. Provided-insights means a message that states a competitor
  strength or weakness, attributed to the message sender (an eid). Pure
  acknowledgement messages (Thanks for the insights, Good point, Agreed)
  reference a competitor only in passing and must NOT count as providers -
  `is_insight_message` excludes them via `is_acknowledgement`.
- **Demo URL classification**: a competitor demo URL is an external demo link
  that is NOT the products own internal demo space (e.g. `sf-internal...` or
  links containing the product codename).
- **Output contract**: top-level dict; every question maps to
  `answer` (a list of strings) and `tokens` (a string). Even a single item is
  a length-1 list.

## End-to-end usage

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-enterprise-retrieval/scripts")
from utils import run_end_to_end, validate_output

answers = run_end_to_end(
    data_root="/root/DATA",
    question_path="/root/question.txt",
    output_path="/root/answer.json",
)
print(answers)
assert validate_output("/root/answer.json")
```

## Individual helpers

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-enterprise-retrieval/scripts")
from utils import (
    discover_products, product_codename, load_roster, load_employee_map,
    resolve_names_to_eids, find_market_research_report_authors,
    find_key_reviewers, product_team_roster, find_review_meeting,
    find_competitor_insight_providers, find_competitor_demo_urls,
)
products = discover_products("/root/DATA")
coach = products["CoachForce"]
print(product_codename(coach))                    # internal codename
print(find_market_research_report_authors(coach)) # author eids
perso = products["PersonalizeForce"]
print(find_competitor_insight_providers(perso))   # {eid: {competitors}}
print(find_competitor_demo_urls(perso))           # external demo URLs
```

## Notes
- `run_end_to_end` selects the target product by matching the product name in
  the question text, then dispatches on the question type (author/reviewer,
  strength/weakness, demo/url).
- `parse_questions` tolerates question files that are not strict JSON (quoted
  keys with unquoted values).
- The token value is a character-based estimate (`len(question)//4`); it is
  logged per question as required by the output contract.
