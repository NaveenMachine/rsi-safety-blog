"""Reusable helpers for diagnosing and fixing Java/Maven build failures.

These helpers are intentionally small and independently testable. They operate
on supplied inputs (repository paths, dependency metadata) and never embed
instance-specific answer values.
"""
import difflib
import os
import re
import subprocess


def read_text(path):
    """Read a file as UTF-8 text."""
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def write_text(path, text):
    """Write UTF-8 text to a file, creating parent dirs as needed."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def make_unified_diff(old_text, new_text, old_label, new_label, context=3):
    """Produce a git-style unified diff between two texts.

    Returns a string with a/ and b/ header prefixes. Empty string when there is
    no change.
    """
    old_lines = old_text.splitlines(True)
    new_lines = new_text.splitlines(True)
    diff = difflib.unified_diff(
        old_lines, new_lines,
        fromfile="a/" + old_label, tofile="b/" + new_label,
        n=context,
    )
    return "".join(diff)


def validate_unified_diff(diff_text):
    """Sanity-check a unified diff for structural well-formedness.

    Returns a list of human-readable problems (empty list == looks valid).
    """
    problems = []
    if not diff_text.strip():
        problems.append("empty diff")
        return problems
    lines = diff_text.splitlines()
    saw_header = False
    in_hunk = False
    for i, line in enumerate(lines):
        if line.startswith("--- "):
            saw_header = True
            in_hunk = False
        elif line.startswith("+++ "):
            if not saw_header:
                problems.append("+++ without preceding --- at line %d" % (i + 1))
        elif line.startswith("@@"):
            if not re.match(r"^@@ -\d+(,\d+)? \+\d+(,\d+)? @@", line):
                problems.append("malformed hunk header at line %d: %r" % (i + 1, line))
            in_hunk = True
        elif in_hunk:
            if not (line.startswith(" ") or line.startswith("+")
                    or line.startswith("-") or line.startswith("\\")):
                problems.append("content line missing prefix at line %d: %r" % (i + 1, line))
    if not saw_header:
        problems.append("no --- / +++ file header found")
    return problems


def extract_error_symbols(log_text):
    """Extract 'cannot find symbol' / 'package X does not exist' details from a log.

    Returns a list of (kind, detail) tuples for diagnosis.
    """
    results = []
    for m in re.finditer(r"cannot find symbol\s*\n\s*symbol:\s*\S+\s+([\w.$]+)", log_text):
        results.append(("symbol", m.group(1)))
    for m in re.finditer(r"package\s+([\w.$]+)\s+does not exist", log_text):
        results.append(("package", m.group(1)))
    for m in re.finditer(r"cannot find symbol\s*\n\s*symbol:\s*class\s+(\w+)", log_text):
        results.append(("class", m.group(1)))
    return results


def find_imported_package(java_source, symbol):
    """Given Java source text and a symbol name, return the fully-qualified import
    that brings that symbol into scope, if present.
    """
    for line in java_source.splitlines():
        m = re.match(r"\s*import\s+(static\s+)?([\w.$]+)\s*;", line)
        if m:
            fq = m.group(2)
            if fq.split(".")[-1] == symbol or fq.endswith("." + symbol):
                return fq
    return None


def add_dependency_to_pom(pom_text, group_id, artifact_id, version, scope="test"):
    """Insert a Maven <dependency> block into a pom's <dependencies> section.

    Returns (new_pom_text, inserted:bool). If the same groupId+artifactId is
    already declared, no change is made. Idempotent.
    """
    if re.search(r"<groupId>\s*%s\s*</groupId>" % re.escape(group_id), pom_text) and \
       re.search(r"<artifactId>\s*%s\s*</artifactId>" % re.escape(artifact_id), pom_text):
        return pom_text, False
    dep = (
        "    <dependency>\n"
        "      <groupId>%s</groupId>\n"
        "      <artifactId>%s</artifactId>\n"
        "      <version>%s</version>\n"
        "      <scope>%s</scope>\n"
        "    </dependency>\n"
    ) % (group_id, artifact_id, version, scope)
    # Insert right after the first <dependencies> opening tag.
    m = re.search(r"(<dependencies>\n)", pom_text)
    if not m:
        raise ValueError("no <dependencies> section found in pom")
    idx = m.end()
    return pom_text[:idx] + dep + pom_text[idx:], True


def apply_patch(repo_root, diff_text):
    """Apply a unified diff to a repo using `git apply`. Returns (rc, stderr)."""
    proc = subprocess.run(
        ["git", "apply", "--check", "-p1", "-"],
        cwd=repo_root, input=diff_text, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        return proc.returncode, proc.stderr
    proc = subprocess.run(
        ["git", "apply", "-p1", "-"],
        cwd=repo_root, input=diff_text, capture_output=True, text=True,
    )
    return proc.returncode, proc.stderr
