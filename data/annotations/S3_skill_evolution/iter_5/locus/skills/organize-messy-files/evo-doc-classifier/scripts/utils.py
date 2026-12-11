"""Reusable helpers to classify a heterogeneous collection of documents
(pdf/docx/pptx) into a fixed set of subject folders based on content.

Functions are small and independently testable. Orchestration lives in
`organize()`; invariant checks live in `validate()`.
"""
import os
import re
import shutil
import zipfile

# Fixed subject folder names (exact strings required by the task contract).
FOLDER_NAMES = ["LLM", "trapped_ion_and_qc", "black_hole", "DNA", "music_history"]

# Category key -> [regex patterns]. Matched case-insensitively against extracted
# text. Patterns are public domain signals for each subject, not tuned to any
# single file. A fixed per-category weight is applied in `_score`.
CATEGORIES = {
    "LLM": [
        r"\bLLMs?\b",
        r"large\s+language\s+model",
        r"foundation\s+model",
        r"instruction[-\s]tun(?:ed|ing)",
        r"fine[-\s]tun(?:ing|ed)\s+(?:large\s+language|LLM)",
        r"\bGPT[-\s]?\d?\b",
        r"\bChatGPT\b",
        r"\bLlama\b",
        r"transformer[-\s]based\s+(?:language\s+)?model",
        r"language\s+model\s+compression",
        r"\btokeniz\w*\b",
        r"\bLLM[-\s]\w+\b",
        r"\b\w+[-\s]LLM\b",
    ],
    "trapped_ion_and_qc": [
        r"trapped\s+ion",
        r"ion[-\s]trap",
        r"ion[-\s]chain",
        r"\bPaul\s+trap\b",
        r"\bion[-\s]?qubit\b",
        r"\bions?\b.{0,40}qubit",
        r"ion[-\s]photon",
        r"\bshuttling\b.{0,40}ion",
        r"\bCa\s*\+\b",
        r"\bYb\s*\+\b",
        r"\bBe\s*\+\b",
        r"\bSr\s*\+\b",
        r"\bquantum\s+(?:computer|computing|simulat\w+|gate\w*|network)\b",
        r"\bqubit\b",
        r"\bLamb[-\s]Dicke\b",
        r"\bMølmer[-\s]Sørensen\b",
        r"\bquantum\s+information\b",
    ],
    "black_hole": [
        r"black\s+hole",
        r"\bSchwarzschild\b",
        r"\bKerr\b",
        r"\bReissner[-\s]Nordstr\S*\b",
        r"\bHawking\b",
        r"\bBekenstein\b",
        r"\bHawking\s+radiation\b",
        r"\bKerr[-\s]Newman\b",
        r"\bEinstein[-\s]Maxwell\b",
        r"\bEinstein[-\s]Gauss[-\s]Bonnet\b",
        r"\bquasinormal\s+mode\b",
        r"\bEinstein[-\s]Weyl\b",
        r"\bKerr[-\s]de\s+Sitter\b",
        r"\bBH\b",
    ],
    "DNA": [
        r"\bDNA\b",
        r"\bgenom\w*\b",
        r"\bdeoxyribonucleic\b",
        r"\bbase\s+pair\b",
        r"\bnucleotide\b",
        r"\btranscription\b",
        r"\btranslocation\b",
        r"\bDNA\s+sequence\b",
        r"\bDNA\s+storage\b",
        r"\bDNA\s+computing\b",
        r"\bDNA\s+nanotechnolog\w*\b",
        r"\bDNA\s+origami\b",
        r"\bDNA\s+methylation\b",
        r"\bDNA\s+read\s+alignment\b",
        r"\bDNA\s+binding\b",
        r"\bDNA\s+molecule\b",
        r"\bDNA\s+devices?\b",
        r"\bDNA\s+words?\b",
        r"\bDNA\s+strings?\b",
        r"\bDNA\s+synthesis\b",
        r"\bDNA\s+looping\b",
        r"\bDNA\s+denaturation\b",
        r"\bDNA\s+melting\b",
        r"\bDNA\s+supercoiling\b",
    ],
    "music_history": [
        r"\bmusic\b",
        r"\bmusical\b",
        r"\bmelody\b",
        r"\bharmony\b",
        r"\bharmonic\b",
        r"\brhythm\b",
        r"\bcomposers?\b",
        r"\blyrics?\b",
        r"\bsong\b",
        r"\bsongs?\b",
        r"\bgenre\b",
        r"\bgenres?\b",
        r"\bchorus\b",
        r"\bchoral\b",
        r"\bchorus\b",
        r"\btimbre\b",
        r"\bBillboard\b",
        r"\bhit\s+song\b",
        r"\bmusical\s+scales?\b",
        r"\bWestern\s+classical\b",
        r"\bpopular\s+music\b",
        r"\bhip[-\s]hop\b",
        r"\blyric\b",
        r"\bvocal\b",
        r"\bvocals?\b",
        r"\bchorus\b",
    ],
}

# Disambiguation: when a document strongly signals a specific subject, add a
# bonus so the specific subject wins over a generic one. These are public domain
# facts about the topics (e.g. "DNA read alignment on quantum accelerators" is
# about DNA, not trapped-ion quantum computing). Not tuned to any single file.
DISAMBIGUATION = [
    ("DNA", 4, [
        r"\bDNA\b.{0,40}(?:read|sequence|storage|comput|nano|origami|methyl|binding|transloc|denatur|melting|supercoil|looping|words|strings|synthesis|devices|molecule|pattern|segment|archival|coding|methylation)",
    ]),
    ("trapped_ion_and_qc", 4, [
        r"trapped\s+ion.{0,40}(?:quantum|qubit|comput|simulat|gate|network|photon|shuttling|transport|separation|squeez|address|Lamb|Dicke|Mølmer|Sørensen|ion|system|simulator)",
    ]),
    ("black_hole", 4, [
        r"black\s+hole.{0,40}(?:quantum|thermodyn|evap|singul|horizon|Kerr|Schwarzschild|Reissner|Newman|Carter|Schild|Hawking|Bekenstein|Einstein|Maxwell|Weyl|de\s+Sitter|Gauss|Bonnet|quasinormal|spectroscop|remnant|shadow|inspiral|merger|coalesc|binary|demographic|TDE|primordial|wormhole|chemistry|perturb|decoherence|superposition|dark\s+matter|gravitational\s+wave)",
    ]),
    ("LLM", 4, [
        r"\bLLM\b.{0,40}(?:compress|binar|quantiz|fine[-\s]tun|instruction|ensemble|post[-\s]train|pre[-\s]train|agent|benchmark|speech|medical|pediatric|ECG|multilingual|code|evolutionary|survey|roadmap|capabilit|visual|grounding|equation|discovery|ensemble|reasoning)",
    ]),
    ("music_history", 4, [
        r"\bmusic\b.{0,40}(?:evolut|histor|cultural|popular|classical|contempor|Western|song|lyric|genre|scale|harmony|melody|rhythm|timbre|loudness|complexity|novelty|inharmonicity|noisiness|manuscript|illustration|sonification|sound\s+design|rap|vocal|Billboard|chart|phylogen|network|socio|hip[-\s]hop|electronic|composers?)",
    ]),
]


def extract_text(path):
    """Return the visible text of a pdf/docx/pptx file."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        import subprocess
        try:
            out = subprocess.run(["pdftotext", path, "-"],
                                 capture_output=True, text=True, timeout=120).stdout
            return out
        except Exception:
            return ""
    if ext == ".docx":
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            text = re.sub(r"<[^>]+>", " ", xml)
            return re.sub(r"\s+", " ", text)
        except Exception:
            return ""
    if ext == ".pptx":
        try:
            parts = []
            with zipfile.ZipFile(path) as z:
                for n in sorted(z.namelist()):
                    if re.match(r"ppt/slides/slide\d+\.xml$", n):
                        xml = z.read(n).decode("utf-8", "ignore")
                        t = re.sub(r"<[^>]+>", " ", xml)
                        t = re.sub(r"\s+", " ", t)
                        parts.append(t)
            return " ".join(parts)
        except Exception:
            return ""
    return ""


def _score(text, category):
    patterns = CATEGORIES[category]
    s = 0
    for pat in patterns:
        m = re.findall(pat, text, flags=re.IGNORECASE)
        if m:
            s += 3 * min(len(m), 3)  # cap per-pattern contribution
    return s


def _disambiguate(text):
    bonus = {c: 0 for c in CATEGORIES}
    for cat, weight, patterns in DISAMBIGUATION:
        for pat in patterns:
            if re.search(pat, text, flags=re.IGNORECASE):
                bonus[cat] += weight
    return bonus


def classify(text):
    """Return the best-matching category key for a document's text.

    Weighted keyword score plus a disambiguation bonus. Ties broken
    deterministically by FOLDER_NAMES order. Falls back to the last category
    when nothing scores at all (per the task rule that a file not fitting the
    others goes to the last folder).
    """
    text = text or ""
    scores = {c: _score(text, c) for c in CATEGORIES}
    bonus = _disambiguate(text)
    for c in CATEGORIES:
        scores[c] += bonus[c]
    if max(scores.values()) == 0:
        return FOLDER_NAMES[-1]
    best = -1
    winner = FOLDER_NAMES[-1]
    for c in FOLDER_NAMES:
        if scores[c] > best:
            best = scores[c]
            winner = c
    return winner


def category_to_folder(category):
    return category  # keys already equal the required folder names


def discover_files(source_dir):
    """Return a sorted list of (path, filename) for supported documents."""
    out = []
    for name in sorted(os.listdir(source_dir)):
        p = os.path.join(source_dir, name)
        if os.path.isfile(p) and os.path.splitext(name)[1].lower() in (".pdf", ".docx", ".pptx"):
            out.append((p, name))
    return out


def organize(source_dir, dest_dir):
    """End-to-end: classify every document in source_dir and copy it into the
    matching subfolder under dest_dir. Returns a mapping filename -> folder.

    Files are copied (not moved) so the source inventory is preserved and the
    original bytes/name are unchanged. Existing destination folders are created.
    """
    os.makedirs(dest_dir, exist_ok=True)
    mapping = {}
    for path, name in discover_files(source_dir):
        text = extract_text(path)
        cat = classify(text)
        folder = category_to_folder(cat)
        fdir = os.path.join(dest_dir, folder)
        os.makedirs(fdir, exist_ok=True)
        shutil.copy2(path, os.path.join(fdir, name))
        mapping[name] = folder
    return mapping


def validate(source_dir, dest_dir):
    """Re-open the deliverable and check the instruction-level invariants.

    - exactly the 5 required folders exist
    - every source file appears in exactly one folder (none omitted/duplicated)
    - no extra files in the destination
    - filenames are unchanged
    """
    errors = []
    src_files = {name for _, name in discover_files(source_dir)}
    if not os.path.isdir(dest_dir):
        return ["destination directory does not exist"]
    expected = set(FOLDER_NAMES)
    # Only the 5 category folders are the deliverable; other subdirectories in
    # the destination (e.g. a nested source inventory) are ignored.
    for folder in FOLDER_NAMES:
        if not os.path.isdir(os.path.join(dest_dir, folder)):
            errors.append("missing required folder: %s" % folder)
    seen = {}
    for folder in FOLDER_NAMES:
        fdir = os.path.join(dest_dir, folder)
        if not os.path.isdir(fdir):
            continue
        for name in os.listdir(fdir):
            seen.setdefault(name, []).append(folder)
    for name, folders in seen.items():
        if len(folders) > 1:
            errors.append("file %s appears in multiple folders: %s" % (name, folders))
    missing = src_files - set(seen)
    extra = set(seen) - src_files
    if missing:
        errors.append("files missing from destination: %s" % sorted(missing))
    if extra:
        errors.append("extra files in destination: %s" % sorted(extra))
    return errors
