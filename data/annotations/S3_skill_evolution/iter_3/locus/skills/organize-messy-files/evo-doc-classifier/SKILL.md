---
name: evo-doc-classifier
description: "Organize a heterogeneous collection of documents (PDF, DOCX, PPTX) into subject folders by reading their text content and classifying each file. Use when a task asks to sort papers/documents into named category folders based on content, e.g. into LLM / trapped_ion_and_qc / black_hole / DNA / music_history. Preserves original filenames and bytes, places every file in exactly one folder, and validates the result."
---

# Heterogeneous Document Classifier

Organize a folder of mixed-format documents into subject folders **by content**.
Each file is read, scored against strong subject-specific lexical signals, and
placed in exactly one folder. Filenames and bytes are preserved (files are
**copied**, not renamed or modified).

## When to use
- A task says: put these PDF/DOCX/PPTX files into N named folders according to
  the subject each document is about.
- The collection is heterogeneous (PDF + OOXML) and large enough that reading
  every file by hand is impractical.

## Subjects and folders (this task)
| key | folder name |
|-----|-------------|
| llm | `LLM` |
| trapped_ion | `trapped_ion_and_qc` |
| black_hole | `black_hole` |
| dna | `DNA` |
| music | `music_history` |

`music_history` is the **catch-all fallback**: a file that does not fit one of
the other four subjects goes there (per the task contract).

## Method (public domain, no instance answers baked in)
1. **Extract text** per format: PDF via `pdftotext` (first few pages), DOCX/PPTX
   by unzipping the OOXML package and stripping XML tags.
2. **Score** the text against strong, specific terms per subject (see
   `STRONG` in `scripts/utils.py`). Generic terms that leak across subjects
   (e.g. `transformer`, `prompt`, `natural language`, `transcription`, a stray
   `dna`) are handled by:
   - **LLM uses only strong, LLM-specific terms** (`large language model`, `llm`,
     `chatgpt`, `gpt-`, `instruction tuning`, `foundation model`) plus a small
     threshold (`LLM_MIN`). Generic NLP terms (`transformer`, `prompt`, `nlp`,
     `natural language`) are deliberately EXCLUDED because music/lyrics papers
     use them too and would otherwise be stolen into the LLM folder.
   - a **quantum-computing override** so a DNA-processing method paper that runs
     on quantum hardware is classified as trapped_ion_and_qc, not DNA,
   - **music as fallback** (never scored), so anything left over lands there.
3. **Classify** each file to the highest-scoring subject (music if none).
4. **Organize**: copy every file into its subject folder under the destination
   root.
5. **Validate**: all 5 folders exist, every source file is placed exactly once,
   no extra/missing files, and bytes are identical to the source.

## End-to-end usage (runnable as written after adapting paths)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-doc-classifier/scripts")
from utils import run, validate

SOURCE = "/root/papers/all"      # folder containing the mixed documents
DEST   = "/root/organized"       # where the 5 subject folders will be created

mapping, result, ok, msgs, scores = run(SOURCE, DEST)
for m in msgs:
    print(m)
print("folders:", {k: len(v) for k, v in result.items()})
assert ok, "validation failed"

# Re-open and re-validate the produced artifact independently:
ok2, msgs2 = validate(SOURCE, DEST)
for m in msgs2:
    print(m)
assert ok2
```

`run(source_dir, dest_root, pages=3, move=False)` orchestrates extract ->
classify -> organize -> validate and returns `(mapping, result, ok, msgs,
scores)`.
- `move=False` (default): files are **copied** into the 5 folders; the source
  folder is left intact. Use this when the task says "do not change files".
- `move=True`: files are **moved** out of the source into the 5 folders; the
  source is emptied. Use this when the task requires "no files left out" in the
  source location.
`validate(source_dir, dest_root, expect_source=True)` re-checks the produced
folders and returns `(ok, msgs)`. With `expect_source=False` it verifies the
source was emptied (move mode). Both are reusable over any supplied input.

Pick the mode from the task wording: if it stresses that the original files
must remain unchanged, copy; if it stresses that nothing may remain in the
source, move.

## Notes for a fresh agent
- Do **not** edit the output files directly; if something is wrong, fix the
  classification logic in `scripts/utils.py` and re-run `run(...)`.
- The classifier reads only the document text; it never reads the background
  doc or any evaluator artifact.
- If a new subject appears in a different task, add its folder to `FOLDERS` and
  its signals to `STRONG`, keeping one subject as the fallback.
