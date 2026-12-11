---
name: evo-document-classifier
description: "Classify a collection of PDF/DOCX/PPTX documents into subject folders by extracting text and scoring subject keywords, with a fallback folder for unmatched files. Use when the task is to sort a mixed document collection into named subject folders without renaming or modifying files."
---

# Document Subject Classifier

Sorts a flat collection of documents (pdf/docx/pptx) into named subject
folders based on extracted content. Preserves filenames and bytes.

## Workflow

1. Extract text per format: `pdftotext` (first 2 pages, full if sparse) for
   PDFs; unzip + XML tag-strip for docx/pptx.
2. Score each subject folder by counting keyword hits in the text.
3. Assign the highest-scoring folder; if all scores are 0, use the
   instruction-specified fallback folder (here: music_history).
4. Move (not copy) each file into `dst/<folder>/<name>`.
5. Validate: source inventory == destination inventory (no missing, extra,
   duplicates, or leftovers).

## Usage (fresh agent)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-document-classifier/scripts")
from utils import organize, validate, FOLDERS

src = "/root/papers/all"
dst = "/root/papers"
mapping = organize(src, dst)
for name, folder in sorted(mapping.items()):
    print(folder, name)
report = validate(dst, expected_files=set(mapping.keys()))
print(report)
assert report["ok"], "inventory mismatch"
```

`organize(src_dir, dst_dir)` moves every file in `src_dir` into
`dst_dir/<folder>/` and returns `{filename: folder}`. `validate(src_dir,
dst_dir)` re-checks that every original file now exists exactly once under the
destination folders. `FOLDERS` lists the five subject folder names in order.

## Notes

- Keyword lists are generic per subject (LLM, trapped-ion/QC, black hole, DNA,
  music history); tune only if a new subject set is supplied by the task.
- The fallback folder is the last one in `FOLDERS`, matching the instruction
  that a file fitting no other subject goes to the last folder.
- Keep extraction artifacts out of `dst_dir`; this skill writes none.
