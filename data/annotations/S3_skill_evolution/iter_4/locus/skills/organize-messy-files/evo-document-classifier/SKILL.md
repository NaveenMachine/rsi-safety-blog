---
name: evo-document-classifier
description: "Classify and organize heterogeneous documents (PDF, DOCX, PPTX) into subject folders by extracting text and scoring against specific domain keyword signals. Use when the task requires sorting a collection of papers/documents into named subject folders based on content."
---

# Document Classifier

Organize a mixed collection of PDF, DOCX, and PPTX files into subject folders
based on their content. Each file is placed in exactly one folder; files that
do not match any subject go to the designated fallback folder.

## Workflow

1. Discover all files in the source directory.
2. Extract text from each file (pdfplumber for PDF, zipfile+XML for DOCX/PPTX).
3. Score the extracted text against per-subject keyword tables using
   **word-boundary** matching.
4. Assign each file to the highest-scoring subject; zero/tie → fallback.
5. Move files into `dest_dir/<subject>/` preserving name and bytes.
6. Validate: all subject folders exist, no leftover files, no duplicates.

## First Python Example (runnable)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-document-classifier/scripts')
from utils import organize_documents, validate_organization, DEFAULT_SUBJECTS

# Source: directory containing the unorganized files
# Dest:   directory where the subject folders will be created
source = "/root/papers/all"
dest   = "/root/papers"

mapping = organize_documents(source, dest, subjects=DEFAULT_SUBJECTS)
for fname, subj in sorted(mapping.items()):
    print(f"{subj:25s}  {fname}")

ok, report = validate_organization(dest, subjects=DEFAULT_SUBJECTS)
print("VALID:", ok)
print("Folders:", {k: len(v) for k, v in report["folders"].items()})
print("Leftover:", report["leftover"])
```

## API Reference

| Function | Purpose |
|----------|---------|
| `extract_text(path)` | Dispatch to format-specific extractor |
| `extract_pdf_text(path)` | PDF text via pdfplumber / pypdf |
| `extract_docx_text(path)` | DOCX text via zipfile+XML regex |
| `extract_pptx_text(path)` | PPTX text via zipfile+slide XML |
| `score_document(text)` | Return {subject: hit_count} (word-boundary) |
| `classify_document(text, subjects, fallback)` | Return best subject |
| `discover_files(source_dir)` | List all files in a directory |
| `organize_documents(source, dest, ...)` | End-to-end: extract, classify, move |
| `validate_organization(dest, subjects, ...)` | Check folder integrity |

## Critical Design Rules (learned from failures)

- **Use specific domain phrases, not generic single words.** Generic terms such
  as `relativistic`, `molecular`, `biological`, `protein`, `sequence`, `gene`,
  `token`, `opera`, `instrument` appear across many physics/science fields and
  cause cross-field misrouting (e.g. a trapped-ion paper whose text contains
  "relativistic" was misfiled under black_hole). Prefer phrases like
  `trapped ion`, `quantum computing`, `black hole`, `dna binding`,
  `large language model`.
- **Match with word boundaries** (`(?<![a-zA-Z0-9])kw(?![a-zA-Z0-9])`) so
  substrings do not match (e.g. `opera` inside `operation`).
- **Audit by reading titles.** After organizing, print the first ~100 chars of
  each file grouped by folder and confirm the topic matches the folder. This is
  the most reliable way to catch semantic misplacements that keyword scores
  alone can miss.
- **Re-run idempotently.** To regenerate after a keyword change, gather all
  files into a staging dir and call `organize_documents(staging, dest)` again.

## Notes

- The fallback subject is the last entry in the `subjects` list by default.
- Files are MOVED (not copied) by default; set `move=False` to copy.
- Original filenames and bytes are preserved; no renaming or content changes.
- Temporary extraction artifacts are not written to disk (all in-memory).
