import os, re, zipfile, subprocess, shutil

FOLDERS = ["LLM", "trapped_ion_and_qc", "black_hole", "DNA", "music_history"]

KEYWORDS = {
    "LLM": ["large language model", "language model", "llm", "gpt", "transformer",
            "instruction tuning", "in-context learning", "prompt", "tokeniz",
            "natural language", "chatbot", "text generation", "machine translation",
            "question answering", "fine-tun", "rlhf", "alignment"],
    "trapped_ion_and_qc": ["trapped ion", "trapped-ion", "ion trap", "ion chain",
            "quantum computing", "qubit", "quantum gate", "quantum error",
            "quantum information", "quantum network", "lamb-dicke", "quantum processor",
            "quantum simulation", "superconducting qubit", "quantum computer"],
    "black_hole": ["black hole", "black-hole", "event horizon", "hawking radiation",
            "accretion", "supermassive", "black holes", "singularity", "gravitational wave",
            "spacetime", "general relativity", "kerr", "schwarzschild"],
    "DNA": ["dna", "genome", "genomic", "sequence", "chromosome", "nucleotide",
            "gene expression", "rna", "protein", "bioinformatics", "genetics",
            "sequencing", "base pair", "genomics"],
    "music_history": ["music", "musical", "composer", "symphony", "opera", "orchestra",
            "score", "melody", "harmony", "baroque", "classical music", "music history",
            "musicians", "conservatory", "instrument"],
}


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        try:
            r = subprocess.run(["pdftotext", "-f", "1", "-l", "2", path, "-"],
                               capture_output=True, text=True, timeout=60)
            txt = r.stdout
            if len(txt.strip()) < 50:
                r = subprocess.run(["pdftotext", path, "-"], capture_output=True,
                                   text=True, timeout=120)
                txt = r.stdout
            return txt
        except Exception:
            return ""
    if ext in (".docx", ".pptx"):
        try:
            z = zipfile.ZipFile(path)
            parts = []
            if ext == ".docx":
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
                parts.append(re.sub(r"<[^>]+>", " ", xml))
            else:
                for n in sorted(z.namelist()):
                    if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                        parts.append(re.sub(r"<[^>]+>", " ",
                                            z.read(n).decode("utf-8", "ignore")))
            txt = " ".join(parts)
            return re.sub(r"\s+", " ", txt)
        except Exception:
            return ""
    return ""


def classify(text):
    t = text.lower()
    scores = {}
    for folder, kws in KEYWORDS.items():
        s = 0
        for kw in kws:
            s += len(re.findall(re.escape(kw), t))
        scores[folder] = s
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "music_history"
    return best


def organize(src_dir, dst_dir):
    for f in FOLDERS:
        os.makedirs(os.path.join(dst_dir, f), exist_ok=True)
    mapping = {}
    for name in sorted(os.listdir(src_dir)):
        p = os.path.join(src_dir, name)
        if not os.path.isfile(p):
            continue
        txt = extract_text(p)
        folder = classify(txt)
        mapping[name] = folder
        shutil.move(p, os.path.join(dst_dir, folder, name))
    return mapping


def validate(dst_dir, expected_files=None, src_dir=None):
    """Validate that all expected files exist exactly once under dst_dir/FOLDERS.
    
    Args:
        dst_dir: destination root containing the 5 subject folders
        expected_files: set/list of original filenames (required if src_dir is empty)
        src_dir: original source dir (used to get file list if expected_files not given)
    """
    if expected_files is None:
        if src_dir and os.path.isdir(src_dir) and os.listdir(src_dir):
            expected_files = set(f for f in os.listdir(src_dir) if os.path.isfile(os.path.join(src_dir, f)))
        else:
            expected_files = set()
    else:
        expected_files = set(expected_files)
    dst_files = set()
    for f in FOLDERS:
        d = os.path.join(dst_dir, f)
        if os.path.isdir(d):
            for x in os.listdir(d):
                if os.path.isfile(os.path.join(d, x)):
                    dst_files.add(x)
    missing = expected_files - dst_files
    extra = dst_files - expected_files
    return {"missing": missing, "extra": extra, "count": len(dst_files),
            "ok": not missing and not extra}
