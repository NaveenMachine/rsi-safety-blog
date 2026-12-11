"""Reusable helpers for translating a Python tokenizer module into idiomatic
Scala 2.13 and validating the resulting source file.

These functions are small and independently testable. They operate purely on
supplied file paths and public semantics; they never read the task's reference
documents or any hidden evaluator artifacts.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

# The class/function names the task requires to be present in the Scala file.
REQUIRED_IDENTIFIERS = [
    "TokenType",
    "Token",
    "BaseTokenizer",
    "StringTokenizer",
    "NumericTokenizer",
    "TemporalTokenizer",
    "UniversalTokenizer",
    "WhitespaceTokenizer",
    "TokenizerBuilder",
    "tokenize",
    "tokenizeBatch",
    "toToken",
    "withMetadata",
]

# Names that are expected to be present as top-level definitions (classes,
# traits, objects or case classes) in the Scala translation.
REQUIRED_TYPES = [
    "TokenType",
    "Token",
    "MutableTokenBatch",
    "TokenContainer",
    "TokenSink",
    "BivariantHandler",
    "BaseTokenizer",
    "StrOrBytes",
    "StringTokenizer",
    "NumericValue",
    "NumericTokenizer",
    "TemporalValue",
    "TemporalTokenizer",
    "TokenizableValue",
    "UniversalTokenizer",
    "TokenRegistry",
    "TokenFunctor",
    "TokenMonad",
    "JsonTokenizer",
    "WhitespaceTokenizer",
    "TokenizerBuilder",
    "Tokenizable",
    "HasLength",
]

# Idiomatic Scala markers that a proficient translation should exhibit.
IDIOMATIC_MARKERS = {
    "sealed trait": r"sealed\s+trait",
    "case class": r"case\s+class",
    "pattern match": r"\bmatch\b",
    "Option": r"\bOption\b|\bNone\b|\bSome\b",
    "Either": r"\bEither\b",
    "camelCase methods": r"def\s+tokenizeBatch\b|def\s+withMetadata\b",
}


def read_file(path: str) -> str:
    """Read and return the full text of a file."""
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def find_deliverable(root: str = "/root", name: str = "Tokenizer.scala") -> str:
    """Locate the Scala deliverable under ``root``.

    Returns the absolute path of the first ``name`` found. Raises
    ``FileNotFoundError`` if none is present.
    """
    for dirpath, _dirnames, filenames in os.walk(root):
        if name in filenames:
            return os.path.join(dirpath, name)
    raise FileNotFoundError(f"No {name} found under {root}")


def find_python_source(root: str = "/root", name: str = "Tokenizer.py") -> str:
    """Locate the Python source module under ``root`` (may not exist)."""
    for dirpath, _dirnames, filenames in os.walk(root):
        if name in filenames:
            return os.path.join(dirpath, name)
    return ""


def extract_python_identifiers(python_source: str) -> set:
    """Extract top-level class and function names from Python source."""
    classes = set(re.findall(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)", python_source, re.M))
    funcs = set(re.findall(r"^\s*def\s+([A-Za-z_][A-Za-z0-9_]*)", python_source, re.M))
    return classes | funcs


def check_required_identifiers(scala_source: str) -> dict:
    """Return a mapping of required identifier -> present (bool)."""
    result = {}
    for ident in REQUIRED_IDENTIFIERS:
        # Match the identifier as a whole word so substrings do not count.
        result[ident] = bool(re.search(r"\b" + re.escape(ident) + r"\b", scala_source))
    return result


def check_required_types(scala_source: str) -> dict:
    """Return a mapping of required type name -> present (bool)."""
    result = {}
    for ident in REQUIRED_TYPES:
        result[ident] = bool(re.search(r"\b" + re.escape(ident) + r"\b", scala_source))
    return result


def check_idiomatic_markers(scala_source: str) -> dict:
    """Return a mapping of idiomatic marker label -> present (bool)."""
    result = {}
    for label, pattern in IDIOMATIC_MARKERS.items():
        result[label] = bool(re.search(pattern, scala_source))
    return result


def validate_scala_source(path: str) -> dict:
    """Validate a Scala source file against instruction-level invariants.

    Returns a dict with a boolean ``ok`` and the detailed checks. Fails closed:
    ``ok`` is True only when every required identifier and required type is
    present and the file is non-trivially idiomatic.
    """
    source = read_file(path)
    ident_check = check_required_identifiers(source)
    type_check = check_required_types(source)
    marker_check = check_idiomatic_markers(source)

    missing_ident = [k for k, v in ident_check.items() if not v]
    missing_types = [k for k, v in type_check.items() if not v]
    missing_markers = [k for k, v in marker_check.items() if not v]

    ok = (not missing_ident) and (not missing_types) and (not missing_markers)
    return {
        "ok": ok,
        "path": path,
        "missing_identifiers": missing_ident,
        "missing_types": missing_types,
        "missing_markers": missing_markers,
        "identifier_check": ident_check,
        "type_check": type_check,
        "marker_check": marker_check,
        "line_count": source.count("\n") + 1,
    }


def run_sbt_validation(project_dir: str, timeout: int = 580) -> dict:
    """Compile and run the Scala test suite for ``project_dir`` with sbt.

    The project must already contain a build.sbt, the main source under
    src/main/scala and the spec under src/test/scala. Returns a dict with
    ``ok`` (True only when sbt exits 0 and reports 'All tests passed').
    """
    try:
        proc = subprocess.run(
            ["sbt", "-batch", "-no-colors", "test"],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "sbt timed out", "output": ""}

    output = (proc.stdout or "") + ("\n" + (proc.stderr or ""))
    ok = proc.returncode == 0 and "All tests passed" in output
    return {"ok": ok, "returncode": proc.returncode, "output": output}


def build_validation_project(
    deliverable: str,
    spec: str,
    build_sbt: str,
    build_properties: str,
    out_dir: str,
) -> str:
    """Assemble a scratch sbt project to validate ``deliverable`` against ``spec``.

    Copies the deliverable to src/main/scala/tokenizer/Tokenizer.scala and the
    spec to src/test/scala/tokenizer/, along with the build files. Returns the
    project directory.
    """
    main_pkg = os.path.join(out_dir, "src", "main", "scala", "tokenizer")
    test_pkg = os.path.join(out_dir, "src", "test", "scala", "tokenizer")
    proj = os.path.join(out_dir, "project")
    for d in (main_pkg, test_pkg, proj):
        os.makedirs(d, exist_ok=True)

    import shutil
    shutil.copyfile(deliverable, os.path.join(main_pkg, "Tokenizer.scala"))
    shutil.copyfile(spec, os.path.join(test_pkg, "Tokenizertest.scala"))
    shutil.copyfile(build_sbt, os.path.join(out_dir, "build.sbt"))
    if build_properties and os.path.exists(build_properties):
        shutil.copyfile(build_properties, os.path.join(proj, "build.properties"))
    return out_dir


def end_to_end_validate(deliverable: str, spec: str, build_sbt: str,
                        build_properties: str, out_dir: str) -> dict:
    """End-to-end: static-validate the deliverable, then run the sbt suite."""
    static = validate_scala_source(deliverable)
    if not static["ok"]:
        return {"ok": False, "static": static, "sbt": None}
    project = build_validation_project(
        deliverable, spec, build_sbt, build_properties, out_dir
    )
    sbt = run_sbt_validation(project)
    return {"ok": bool(static["ok"] and sbt["ok"]), "static": static, "sbt": sbt}


def main(argv=None) -> int:
    """CLI: static-validate a Scala deliverable and print a JSON report."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: utils.py <Tokenizer.scala>", file=sys.stderr)
        return 2
    report = validate_scala_source(argv[0])
    import json
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
