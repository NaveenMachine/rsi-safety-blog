---
name: evo-doc-classifier
description: "Classify a mixed collection of PDF/DOCX/PPTX documents into a fixed set of subject folders based on document content. Use when asked to organize/sort a folder of papers or documents into named category folders by their subject, or to route heterogeneous documents into topic buckets. Handles text extraction (pdftotext + ZIP/XML for docx/pptx), weighted keyword scoring with disambiguation, deterministic fallback, and post-organization invariant validation (no omitted/duplicated/renamed files)."
---

# Document Subject Classifier

Organize a directory of heterogeneous documents (`.pdf`, `.docx`, `.pptx`) into a
fixed set of subject folders based on the **content** of each document, never the
filename. Each document goes into exactly one folder; a document that matches none
of the others falls into the last folder in the fixed list. Original filenames and
bytes are preserved (files are copied, not moved or renamed).

## When to use

- "Sort these papers/documents into N subject folders by topic."
- "Organize a mixed folder of pdf/docx/pptx into categories."
- Any task that requires routing documents into a known set of topic buckets.

## Workflow

1. **Discover** the input files (only `.pdf`, `.docx`, `.pptx` are supported).
2. **Extract** text per format:
   - PDF → `pdftotext` (the title + abstract in the first pages carry the subject).
   - DOCX / PPTX → open as a ZIP and strip XML tags from `word/document.xml`
     (DOCX) or each `ppt/slides/slideN.xml` (PPTX). No third-party parser needed.
3. **Classify** each document with a weighted keyword score plus a disambiguation
   bonus. Ties break by the fixed folder order; an all-zero score falls back to the
   last folder.
4. **Organize** by copying each file into its folder under the destination.
5. **Validate** the deliverable: exactly the expected folders exist, every source
   file appears in exactly one folder, no extras, filenames unchanged.

The category set and folder names are passed in (or default to the task's five
subjects). Keyword patterns are public-domain signals for each subject, not tuned
to any single file; the disambiguation rules resolve cross-topic papers (e.g. a
"DNA read alignment on quantum accelerators" paper is DNA, not trapped-ion QC).

## End-to-end example (runnable as written)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-doc-classifier/scripts')
from utils import organize, validate, FOLDER_NAMES

source = '/root/papers/all'          # directory containing the documents
dest   = '/root/papers'              # where the 5 folders will be created

mapping = organize(source, dest)     # copy each file into its subject folder
errors  = validate(source, dest)     # re-open and check invariants

for name, folder in sorted(mapping.items()):
    print(f"{folder:20s} {name}")
print("VALIDATION:", "OK" if not errors else errors)
```

`organize()` returns `{filename: folder}` and `validate()` returns a list of
problems (empty list == success). Both take only runtime paths, so the skill works
on any collection with the same five subjects.

## Notes

- Keep temporary extraction artifacts OUT of the destination collection.
- If a PDF has no extractable text layer (scanned), `extract_text` returns "" and
  the document falls back to the last folder; for such a collection add OCR before
  classifying. The default collection here is text-based.
- To use a different set of subjects, edit `FOLDER_NAMES` and `CATEGORIES` in
  `scripts/utils.py` (keys must equal the folder names).
