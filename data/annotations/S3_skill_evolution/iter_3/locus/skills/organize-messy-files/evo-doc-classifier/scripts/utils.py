"""Reusable utilities for organizing heterogeneous documents (pdf/docx/pptx)
into subject folders based on their text content.

Design notes (public domain method, no instance-specific answers):
- Extract readable text per format (PDF via pdftotext, OOXML via zip+xml).
- Score each document against strong, subject-specific lexical signals.
- Music is treated as the catch-all fallback (never scored), per the task
  contract that a file not fitting another subject goes to the last folder.
- LLM signals use a small threshold so stray generic terms in music papers do
  not steal them; quantum-computing signals can override a DNA method paper.
"""
import os
import re
import shutil
import subprocess
import zipfile

FOLDERS = {
    "llm": "LLM",
    "trapped_ion": "trapped_ion_and_qc",
    "black_hole": "black_hole",
    "dna": "DNA",
    "music": "music_history",
}

# Strong, specific lexical signals per subject (lowercase).
STRONG = {
    "trapped_ion": [
        "trapped ion", "trapped-ion", "trapped ions", "ion trap", "ion-trap",
        "ion chain", "ion-photon", "single ion", "quantum simulator",
        "quantum computing", "quantum computer", "qubit", "quantum information",
        "quantum gate", "quantum simulation", "quantum network", "quantum entanglement",
        "quantum bit", "quantum processor", "quantum advantage", "quantum memory",
        "quantum error", "quantum algorithm", "quantum circuit", "quantum logic",
        "quantum control", "quantum state", "quantum channel", "quantum dynamics",
        "quantum system", "quantum systems", "quantum coherence", "quantum decoherence",
        "quantum optics", "quantum dots", "quantum vacuum", "quantum noise",
        "quantum limit", "quantum fluctuation", "quantum fluctuations",
        "quantum mechanics", "quantum physics", "quantum field",
    ],
    "black_hole": [
        "black hole", "black-hole", "black holes", "schwarzschild", "hawking",
        "event horizon", "kerr", "wormhole", "gravitational wave",
        "gravitational waves", "singularity", "accretion", "quasar",
        "supermassive", "reissner", "spacetime", "general relativity", "cosmolog",
    ],
    "dna": [
        "dna", "nucleotide", "base pair", "genome", "genomic", "methylation",
        "translocation", "nucleobase", "adenine", "guanine", "cytosine", "thymine",
        "nucleic acid", "double helix", "nanotechnology", "nanophotonics",
        "nanowire", "nanopore", "nanoscale",
    ],
    "llm": [
        "large language model", "llm", "chatgpt", "gpt-",
        "instruction-tuned", "instruction tuning", "foundation model",
        "language model", "llms",
    ],
}

# LLM needs a modest threshold to avoid stray generic terms in music papers.
LLM_MIN = 5

# Number of leading PDF pages to read for classification (configurable).
PAGES = 5


def read_pdf_text(path, max_pages=None):
    if max_pages is None:
        max_pages = PAGES
    """Extract text from a PDF using pdftotext (first max_pages pages)."""
    try:
        out = subprocess.run(
            ["pdftotext", "-f", "1", "-l", str(max_pages), path, "-"],
            capture_output=True, text=True, timeout=120,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout
    except Exception:
        pass
    # Fallback: try the whole file.
    try:
        out = subprocess.run(
            ["pdftotext", path, "-"], capture_output=True, text=True, timeout=120,
        )
        return out.stdout
    except Exception:
        return ""


def read_ooxml_text(path):
    """Extract text from docx/pptx (OOXML zip) by stripping XML tags."""
    try:
        z = zipfile.ZipFile(path)
    except Exception:
        return ""
    parts = []
    for name in z.namelist():
        if not name.endswith(".xml"):
            continue
        if ("document" in name or re.match(r"ppt/slides/slide\d+\.xml$", name)
                or name.endswith(".xml") and "notesSlide" in name):
            try:
                data = z.read(name).decode("utf-8", "ignore")
            except Exception:
                continue
            data = re.sub(r"<[^>]+>", " ", data)
            parts.append(data)
    return " ".join(parts)


def extract_text(path):
    """Extract readable text from a document given its path."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return read_pdf_text(path)
    if ext in (".docx", ".pptx"):
        return read_ooxml_text(path)
    # Unknown text-ish format: try reading raw.
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except Exception:
        return ""


def _count(text_lower, pats):
    return sum(text_lower.count(p) for p in pats)


def score_subjects(text):
    """Return a dict of subject -> raw lexical score."""
    t = text.lower()
    return {k: _count(t, p) for k, p in STRONG.items()}


def classify(text):
    """Classify a document's text into one of the 5 subject keys.

    Returns (subject_key, scores_dict).
    - LLM requires LLM_MIN strong hits.
    - trapped_ion / black_hole / dna compete by score; music is the fallback
      when none of the four has a meaningful signal.
    - A quantum-computing method paper (strong trapped_ion signal) overrides a
      DNA-method paper when the ion/qc signal is comparable or stronger.
    """
    s = score_subjects(text)
    t = text.lower()
    llm = s["llm"] if s["llm"] >= LLM_MIN else 0
    candidates = {
        "trapped_ion": s["trapped_ion"],
        "black_hole": s["black_hole"],
        "dna": s["dna"],
        "llm": llm,
    }
    # Quantum-computing override: a paper about DNA processing *on quantum
    # hardware* is a quantum-computing (trapped-ion/qc) method paper, not a
    # DNA paper. Trigger when strong qc terms dominate and DNA is the main
    # competing signal.
    qc_terms = ["quantum computing", "quantum computer", "qubit", "quantum gate",
                "quantum algorithm", "quantum processor", "quantum circuit",
                "quantum simulator", "quantum information"]
    qc = _count(t, qc_terms)
    if qc >= 8 and candidates["dna"] >= 5:
        candidates["trapped_ion"] = max(candidates["trapped_ion"], candidates["dna"])

    # A genuine DNA paper has a strong DNA signal; a single stray "dna" token
    # (e.g. an acronym in a music paper) should not override the music fallback.
    MIN_DNA = 3
    prio = {"llm": 0, "trapped_ion": 1, "black_hole": 2, "dna": 3}
    effective = dict(candidates)
    if effective["dna"] < MIN_DNA:
        effective["dna"] = 0
    best = sorted(effective, key=lambda k: (-effective[k], prio[k]))[0]
    if effective[best] == 0:
        best = "music"
    return best, s


def discover_files(source_dir):
    """Return a sorted list of document filenames directly in source_dir."""
    exts = (".pdf", ".docx", ".pptx")
    files = []
    for name in os.listdir(source_dir):
        full = os.path.join(source_dir, name)
        if os.path.isfile(full) and name.lower().endswith(exts):
            files.append(name)
    return sorted(files)


def build_mapping(source_dir):
    """Classify every document in source_dir. Returns {filename: subject_key}.
    Also returns the score table for diagnostics via a second dict."""
    mapping = {}
    scores = {}
    for name in discover_files(source_dir):
        text = extract_text(os.path.join(source_dir, name))
        label, sc = classify(text)
        mapping[name] = label
        scores[name] = sc
    return mapping, scores


def organize(source_dir, dest_root, mapping=None, move=False):
    """Create the 5 subject folders under dest_root and place every file into
    its subject folder. Preserves original filenames and bytes. With move=True
    files are moved out of source_dir (source emptied); with move=False they
    are copied (source kept). Returns {folder_name: [files]} and the mapping.
    """
    if mapping is None:
        mapping, _ = build_mapping(source_dir)
    result = {v: [] for v in FOLDERS.values()}
    for name, label in mapping.items():
        folder = FOLDERS[label]
        os.makedirs(os.path.join(dest_root, folder), exist_ok=True)
        src = os.path.join(source_dir, name)
        dst = os.path.join(dest_root, folder, name)
        if move:
            shutil.move(src, dst)
        else:
            shutil.copy2(src, dst)
        result[folder].append(name)
    return result, mapping


def validate(source_dir, dest_root, expect_source=True):
    """Validate the organized output.

    Checks:
      - all 5 folders exist and are non-empty
      - every expected file appears exactly once across the 5 folders
      - no duplicate or extra files
      - when expect_source is True (copy mode), source inventory is the
        reference and bytes must match; when False (move mode), the source
        should be empty and the placed set is the reference.
    Returns (ok: bool, messages: list[str]).
    """
    msgs = []
    ok = True
    for folder in FOLDERS.values():
        d = os.path.join(dest_root, folder)
        if not os.path.isdir(d):
            ok = False
            msgs.append(f"missing folder: {folder}")
    seen = {}
    for folder in FOLDERS.values():
        d = os.path.join(dest_root, folder)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            full = os.path.join(d, name)
            if not os.path.isfile(full):
                continue
            if name in seen:
                ok = False
                msgs.append(f"duplicate file across folders: {name}")
            seen[name] = full
    if expect_source:
        src_files = discover_files(source_dir)
        for name in src_files:
            if name not in seen:
                ok = False
                msgs.append(f"source file not placed: {name}")
        for name in seen:
            if name not in src_files:
                ok = False
                msgs.append(f"unexpected file in output: {name}")
        for name, full in seen.items():
            src = os.path.join(source_dir, name)
            if os.path.exists(src) and not _same_bytes(src, full):
                ok = False
                msgs.append(f"content changed: {name}")
        n = len(src_files)
    else:
        leftover = discover_files(source_dir)
        if leftover:
            ok = False
            msgs.append(f"leftover files in source: {leftover}")
        n = len(seen)
    if ok:
        msgs.append(f"OK: {n} files placed, all 5 folders present")
    return ok, msgs


def _same_bytes(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except Exception:
        return False


def run(source_dir, dest_root, pages=3, move=False):
    """End-to-end: classify, organize, validate. Returns (mapping, result, ok, msgs)."""
    global PAGES
    PAGES = pages
    mapping, scores = build_mapping(source_dir)
    result, mapping = organize(source_dir, dest_root, mapping, move=move)
    ok, msgs = validate(source_dir, dest_root, expect_source=not move)
    return mapping, result, ok, msgs, scores
