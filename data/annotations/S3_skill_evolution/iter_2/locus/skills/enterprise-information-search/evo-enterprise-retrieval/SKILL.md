---
name: evo-enterprise-retrieval
description: "Retrieve answers to enterprise data questions over heterogeneous JSON exports (product files with slack/documents/urls/prs/meeting records plus employee metadata). Use when a task asks to find employee IDs of document authors/reviewers, team members who gave insights on competitor products, or competitor demo URLs, and write the results to an answer.json with per-question token logs. Derives schema, identities, and answers at runtime from the supplied data." 
---

# Enterprise Information Retrieval

Retrieve structured answers over enterprise JSON exports. The data layout is:

- `products/<Product>.json` — a dict of record types: `slack`, `documents`,
  `meeting_transcripts`, `meeting_chats`, `urls`, `prs`.
- `metadata/employee.json` — authoritative `employee_id -> {name, role, ...}`.
- `metadata/salesforce_team.json`, `metadata/customers_data.json` — org/customer refs.

Questions come from a file (may be strict JSON or loose `qid: text` lines) and map
to three intent kinds, all derived from the question wording at runtime:

- **report_people** — "authors and key reviewers of the <Doc Type> Report for the
  <Product>" → author + reviewers who gave concrete section-level feedback.
- **competitor_insights** — "insights on the strengths and weaknesses of
  <Product>'s competitor products" → people who described a competitor's features
  or weaknesses (not mere acknowledgements).
- **competitor_demos** — "demo URLs ... for <Product>'s competitor products" →
  external competitor demo links (not the product's own internal `sf-internal` demos).

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-enterprise-retrieval/scripts')
import utils

# data_dir contains products/ and metadata/; question_path is the questions file
result = utils.run_retrieval('/root/DATA', '/root/question.txt', '/root/answer.json')

# Reopen the deliverable and check instruction-level invariants
ok, problems = utils.validate_answer('/root/answer.json')
print(result)
print('VALID:', ok, problems)
```

`run_retrieval` discovers the schema, parses each question into an intent,
resolves the product against the actual `products/` files, builds an evidence
ledger, and writes `answer.json` in the required shape:

```json
{ "q1": {"answer": ["..."], "tokens": "..."}, ... }
```

Every answer is a JSON list (length 1 for single-item answers); `tokens` is a
string estimate of the retrieval corpus size for that question.

## Key helpers (each independently testable)

- `discover_product_record_types(path)` — top-level record-type keys of a product file.
- `load_employee_index(metadata_dir)` — `employee_id -> record` map.
- `parse_questions_file(path)` — robust question parsing (strict JSON or loose keys).
- `parse_question(qid, text)` — intent: `{product, doc_type, kind}`.
- `find_documents_by_type(data, doc_type)` / `document_author_ids(docs)` — authorship.
- `find_reviewers_of_document(data, doc_id)` — bounded window of concrete section-level feedback.
- `find_competitor_products(data)` — competitor names from "X, a competitor product".
- `competitor_insight_providers(data)` — evidence ledger of substantive insight providers.
- `find_competitor_demo_urls(data)` — external competitor demo URLs.
- `assemble_answer(answers, corpus)` / `write_answer(path, result)` — output assembly.
- `validate_answer(path)` — fail-closed invariant checks on the deliverable.

## Methodology notes (why these rules)

- **Identity resolution**: answer with stable `employee_id` values, never display
  names (names are ambiguous across the 500+ employee roster). Resolve names only
  for diagnostics.
- **Authorship vs review**: the document `author` field gives authorship. Reviewers
  are people who, in the thread right after the author shares the doc and before the
  author's "updated/final" acknowledgement, give concrete feedback that names a
  document section. Co-occurrence, attendance, or thanks do NOT count.
- **Competitor insight vs mention**: a person counts only if they contributed
  analytical content (features, weaknesses, challenges, capabilities) about a
  competitor. "Thanks for the insights" and demo-link shares are excluded.
- **Demo URL classification**: competitor demo URLs are external (non `sf-internal`)
  links whose context names a competitor. The product's own `demo_N` internal links
  are not competitor demos.
- **No hard-coded answers**: product names, doc types, competitor names, and all
  IDs are derived from the supplied files at runtime.
