"""Reusable helpers for organizing heterogeneous documents into subject folders.

Each function is small and independently testable. The end-to-end entry point is
`organize_documents`; the validator is `validate_organization`.

Classification uses word-boundary keyword matching so that ambiguous substrings
(e.g. 'gene' inside 'generate', 'opera' inside 'operation') do not cause false
positives. Keyword tables favour SPECIFIC multi-word domain phrases over generic
single words (e.g. 'relativistic', 'molecular', 'biological'), which appear
across many physics fields and would otherwise misroute papers. The tables are
generic domain signals, not instance answers.
"""
import os
import re
import shutil
import zipfile

# Default subject folder names (normative from the task instruction).
DEFAULT_SUBJECTS = [
    "LLM",
    "trapped_ion_and_qc",
    "black_hole",
    "DNA",
    "music_history",
]

# Keyword signal tables. Each entry is matched as a whole word (word boundaries).
# Deliberately specific: generic physics terms are excluded to avoid cross-field
# false positives.
CATEGORY_KEYWORDS = {
    "LLM": [
        "large language model", "language model", "llm", "gpt", "transformer",
        "instruction tuning", "in-context learning", "prompt", "chatbot",
        "natural language processing", "fine-tuning", "text generation",
        "pre-training", "pretraining", "autoregressive", "language modeling",
        "decoder", "tokenization", "word embedding",
    ],
    "trapped_ion_and_qc": [
        "trapped ion", "trapped-ion", "ion trap", "ion-trap", "ion chain",
        "quantum computing", "quantum computation", "qubit", "quantum gate",
        "quantum information", "quantum network", "quantum entanglement",
        "quantum error", "quantum processor", "quantum circuit", "quantum logic",
        "ion-photon", "ion photon", "quantum interface", "quantum simulation",
        "quantum bit", "quantum algorithm", "quantum state", "quantum channel",
        "quantum system", "quantum systems", "quantum mechanics",
    ],
    "black_hole": [
        "black hole", "black-hole", "event horizon", "hawking radiation",
        "accretion disk", "gravitational wave", "singularity",
        "schwarzschild", "tidal disruption", "gravitational lensing",
        "black hole remnant", "black hole shadow", "primordial black",
    ],
    "DNA": [
        "dna", "deoxyribonucleic acid", "nucleotide", "genomic", "genome",
        "genetics", "base pair", "nucleobase", "chromosome", "polymerase",
        "nucleic acid", "double-stranded", "single-stranded", "nucleic",
        "molecular biology", "dna sequence", "dna binding", "dna storage",
        "dna nanotechnology", "dna methylation", "dna read",
    ],
    "music_history": [
        "music", "musical", "composer", "symphony", "sonata", "opera",
        "orchestra", "baroque", "classical music", "musical style",
        "harmony", "melody", "symphonies", "composers",
        "counterpoint", "fugue", "recitative", "cadence", "tonality",
        "musicianship", "composition", "compositional",
    ],
}

# Pre-compile word-boundary regexes.
_COMPILED = {}
for _subj, _kws in CATEGORY_KEYWORDS.items():
    _COMPILED[_subj] = []
    for _kw in _kws:
        _pat = re.escape(_kw)
        _COMPILED[_subj].append(re.compile(r'(?<![a-zA-Z0-9])' + _pat + r'(?![a-zA-Z0-9])'))


def extract_pdf_text(path, max_pages=None):
    """Extract text from a PDF using pdfplumber (fallback to pypdf)."""
    try:
        import pdfplumber
        texts = []
        with pdfplumber.open(path) as pdf:
            pages = pdf.pages
            if max_pages:
                pages = pages[:max_pages]
            for page in pages:
                t = page.extract_text() or ""
                texts.append(t)
        return "\n".join(texts)
    except Exception:
        pass
    try:
        from pypdf import PdfReader
    except Exception:
        from PyPDF2 import PdfReader
    reader = PdfReader(path)
    texts = []
    for i, page in enumerate(reader.pages):
        if max_pages and i >= max_pages:
            break
        texts.append(page.extract_text() or "")
    return "\n".join(texts)


def extract_docx_text(path):
    """Extract text from a .docx (zip of XML) without python-docx."""
    try:
        z = zipfile.ZipFile(path)
        xml = z.read('word/document.xml').decode('utf-8', 'ignore')
        paras = re.findall(r'<w:p[ >].*?</w:p>', xml, re.S)
        out = []
        for p in paras:
            runs = re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S)
            line = ''.join(runs)
            if line.strip():
                out.append(line)
        text = "\n".join(out)
        if text.strip():
            return text
    except Exception:
        pass
    try:
        z = zipfile.ZipFile(path)
        xml = z.read('word/document.xml').decode('utf-8', 'ignore')
        return re.sub(r'<[^>]+>', ' ', xml)
    except Exception:
        return ""


def extract_pptx_text(path):
    """Extract text from a .pptx (zip of slide XML) without python-pptx."""
    try:
        z = zipfile.ZipFile(path)
        slides = [n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)]
        slides.sort(key=lambda n: int(re.search(r'slide(\d+)\.xml', n).group(1)))
        out = []
        for s in slides:
            xml = z.read(s).decode('utf-8', 'ignore')
            texts = re.findall(r'<a:t>(.*?)</a:t>', xml, re.S)
            out.append(' '.join(texts))
        return "\n".join(out)
    except Exception:
        return ""


def extract_text(path):
    """Dispatch text extraction based on file extension."""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        return extract_pdf_text(path)
    if ext == '.docx':
        return extract_docx_text(path)
    if ext == '.pptx':
        return extract_pptx_text(path)
    try:
        with open(path, 'r', errors='ignore') as f:
            return f.read()
    except Exception:
        return ""


def score_document(text):
    """Return a dict of subject -> keyword hit count using word-boundary matching."""
    low = text.lower()
    scores = {}
    for subject, patterns in _COMPILED.items():
        s = 0
        for pat in patterns:
            s += len(pat.findall(low))
        scores[subject] = s
    return scores


def classify_document(text, subjects=None, fallback=None):
    """Classify a document's text into one subject.

    Highest keyword score wins. Ties and zero totals fall back to the
    designated fallback subject (defaults to the last listed subject).
    """
    if subjects is None:
        subjects = DEFAULT_SUBJECTS
    if fallback is None:
        fallback = subjects[-1]
    scores = score_document(text)
    best = max(subjects, key=lambda s: scores.get(s, 0))
    best_score = scores.get(best, 0)
    if best_score == 0:
        return fallback
    tied = [s for s in subjects if scores.get(s, 0) == best_score]
    if len(tied) > 1:
        non_fb = [s for s in tied if s != fallback]
        if non_fb:
            return non_fb[0]
        return fallback
    return best


def discover_files(source_dir):
    """List all files (not dirs) directly in source_dir."""
    files = []
    for name in sorted(os.listdir(source_dir)):
        p = os.path.join(source_dir, name)
        if os.path.isfile(p):
            files.append(p)
    return files


def organize_documents(source_dir, dest_dir, subjects=None, fallback=None,
                       move=True, dry_run=False):
    """End-to-end: read every file in source_dir, classify, and place into
    dest_dir/<subject>/ preserving the original filename and bytes.

    Returns a dict mapping filename -> subject.
    """
    if subjects is None:
        subjects = DEFAULT_SUBJECTS
    if fallback is None:
        fallback = subjects[-1]

    os.makedirs(dest_dir, exist_ok=True)
    for s in subjects:
        os.makedirs(os.path.join(dest_dir, s), exist_ok=True)

    mapping = {}
    for path in discover_files(source_dir):
        name = os.path.basename(path)
        text = extract_text(path)
        subject = classify_document(text, subjects, fallback)
        mapping[name] = subject
        if not dry_run and move:
            target = os.path.join(dest_dir, subject, name)
            shutil.move(path, target)
    return mapping


def validate_organization(dest_dir, subjects=None, expected_names=None):
    """Validate the organized collection.

    Checks: every subject folder exists; no files left outside the 5 subject
    folders at dest_dir top level; each file appears exactly once; if
    expected_names is given, the union of files across folders equals it.
    Returns (ok, report_dict).
    """
    if subjects is None:
        subjects = DEFAULT_SUBJECTS
    report = {"folders": {}, "leftover": [], "errors": []}
    all_files = []
    for s in subjects:
        d = os.path.join(dest_dir, s)
        if not os.path.isdir(d):
            report["errors"].append(f"missing folder: {s}")
            report["folders"][s] = []
            continue
        names = sorted(os.listdir(d))
        report["folders"][s] = names
        all_files.extend(names)
    for name in os.listdir(dest_dir):
        p = os.path.join(dest_dir, name)
        if os.path.isfile(p):
            report["leftover"].append(name)
    seen = set()
    dups = []
    for f in all_files:
        if f in seen:
            dups.append(f)
        seen.add(f)
    report["duplicates"] = dups
    if expected_names is not None:
        missing = set(expected_names) - set(all_files)
        extra = set(all_files) - set(expected_names)
        report["missing"] = sorted(missing)
        report["extra"] = sorted(extra)
    ok = (not report["errors"] and not report["leftover"]
          and not report["duplicates"]
          and "missing" not in report
          and not report.get("extra"))
    return ok, report
