"""Validation entry point: check required identifiers and compile the file."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import read_text, write_text, run, REQUIRED_NAMES


def check_names(source):
    """Return list of required identifiers missing from the source."""
    return [n for n in REQUIRED_NAMES if n not in source]


def compile_check(path, timeout=600):
    """Compile the file with a minimal circe build. Return (ok, message)."""
    base = tempfile.mkdtemp(prefix="tokcompile_")
    try:
        build = os.path.join(base, "build.sbt")
        write_text(build, """ThisBuild / scalaVersion := "2.13.12"
lazy val root = (project in file("."))
  .settings(
    name := "scala-tokenizer",
    libraryDependencies ++= Seq(
      "io.circe" %% "circe-core" % "0.14.6",
      "io.circe" %% "circe-parser" % "0.14.6"
    )
  )
""")
        srcdir = os.path.join(base, "src", "main", "scala", "tokenizer")
        os.makedirs(srcdir, exist_ok=True)
        write_text(os.path.join(srcdir, "Tokenizer.scala"), read_text(path))
        rc, out, err = run(["sbt", "-batch", "compile"], cwd=base, timeout=timeout)
        ok = rc == 0
        return ok, (out + "\n" + err)[-4000:]
    finally:
        # Shut down any sbt server, then clean up best-effort.
        run(["sbt", "shutdown"], cwd=base, timeout=60)
        shutil.rmtree(base, ignore_errors=True)


def validate(path, do_compile=True, timeout=600):
    """Validate the Scala file. Return (ok, report_lines)."""
    lines = []
    source = read_text(path)
    missing = check_names(source)
    if missing:
        lines.append(f"FAIL missing required names: {missing}")
    else:
        lines.append(f"OK all {len(REQUIRED_NAMES)} required names present")
    ok = not missing
    if do_compile:
        cok, msg = compile_check(path, timeout=timeout)
        lines.append("OK compiles with Scala 2.13 + circe" if cok else "FAIL compile: " + msg)
        ok = ok and cok
    return ok, lines


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "/root/Tokenizer.scala"
    ok, lines = validate(path, do_compile=("--no-compile" not in sys.argv))
    print("\n".join(lines))
    sys.exit(0 if ok else 1)
