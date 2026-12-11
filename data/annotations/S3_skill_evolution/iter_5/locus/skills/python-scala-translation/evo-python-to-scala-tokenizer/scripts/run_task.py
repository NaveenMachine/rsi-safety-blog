"""End-to-end entry point: generate the Scala tokenizer, compile it, and validate.

Usage:
    python3 run_task.py <output_scala_path> [classdir]

It writes the Scala source, compiles it with `scalac` (Scala 2.13) against the
circe jars resolved from the local coursier/sbt cache, and re-reads the emitted
file to check the required elements. It exits non-zero on any failure.
"""

from __future__ import annotations

import glob
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scala_generator import generate_scala, validate_source, SCALA_SOURCE


def _find_circe_jars() -> list:
    """Locate the full circe dependency closure (circe + cats + jawn + ...) in caches."""
    roots = [
        os.path.expanduser("~/.cache/coursier"),
        os.path.expanduser("~/.ivy2"),
        os.path.expanduser("~/.m2"),
    ]
    # Patterns covering circe and its transitive deps on the JVM for Scala 2.13.
    patterns = [
        "circe-*.jar",
        "cats-core_2.13*.jar",
        "cats-kernel_2.13*.jar",
        "jawn-parser_2.13*.jar",
        "jawn-ast_2.13*.jar",
        "scala-xml_2.13*.jar",
    ]
    jars = []
    for root in roots:
        if os.path.isdir(root):
            for pat in patterns:
                jars.extend(glob.glob(os.path.join(root, "**", pat), recursive=True))
    seen = set()
    unique = []
    for j in jars:
        key = os.path.basename(j)
        if key not in seen:
            seen.add(key)
            unique.append(j)
    return unique


def compile_scala(source_path: str, classdir: str) -> subprocess.CompletedProcess:
    """Compile the Scala source with scalac, adding circe jars to the classpath."""
    os.makedirs(classdir, exist_ok=True)
    jars = _find_circe_jars()
    cp = os.pathsep.join(jars)
    cmd = ["scalac", "-d", classdir]
    if cp:
        cmd += ["-classpath", cp]
    cmd.append(source_path)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def run(output_path: str, classdir: str) -> int:
    generate_scala(output_path)
    with open(output_path, "r", encoding="utf-8") as handle:
        source = handle.read()
    problems = validate_source(source)
    if problems:
        for p in problems:
            print(f"VALIDATE: {p}")
        return 2
    print(f"generated {output_path} ({len(source)} bytes)")
    print(f"found {len(_find_circe_jars())} circe jars")
    proc = compile_scala(output_path, classdir)
    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print(proc.stderr)
    if proc.returncode != 0:
        print(f"COMPILE FAILED (rc={proc.returncode})")
        return 3
    print("COMPILE OK")
    return 0


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "/root/Tokenizer.scala"
    cdir = sys.argv[2] if len(sys.argv) > 2 else "/root/.tokenizer_classes"
    sys.exit(run(out, cdir))
