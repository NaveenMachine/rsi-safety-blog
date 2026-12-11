---
name: evo-java-build-fix
description: "Diagnose and fix Maven/Java CI build failures (BugSwarm-style artifacts) and emit valid git-style unified diff patches. Use when a task asks to analyze a failing Java build, write failed_reasons.txt, produce patch_{i}.diff files, and apply them to fix the build. Handles encoding-fragile compiler-diagnostic test assertions, POM path-reference integrity, JDK selection, and multi-module reactor root-cause analysis."
---

# Java Build Failure Diagnosis & Fix

Fix build errors in a Maven-based Java repository (typically a BugSwarm CI
artifact) and express the fix as standard unified diff files that `git apply`
accepts. The build script (`.travis.yml`) is the CI contract: fix the code or
project configuration so the build passes under the *exact* original
invocation — do not edit the build script to skip failing phases.

## Workflow

1. **Discover** the repo root, `.travis.yml`, and the POM referenced by the
   `script:` phase (`-f <pom>`). Verify the referenced file resolves
   (case-sensitive). An unresolved path is an early startup failure; a
   compilation/test/plugin failure appears later — let the observed error
   decide the category.
2. **Reproduce** by running the exact build command under the CI JDK
   (`jdk_switcher use <jdk>`). Capture the log.
3. **Root-cause** from the log: parse the Reactor Summary for the first
   `FAILURE` module (earliest failing module, not downstream cascades), and
   extract `Failed tests:` / `<<< FAILURE!` lines.
4. **Fix** minimally and re-verify. A common root cause: a test asserts on
   `diagnostics.get(0)` (the *first* javac diagnostic). Under an ASCII platform
   charset, javac emits `unmappable character for encoding ASCII` before the
   real error, so the index-based assertion sees the wrong message. Make the
   assertion robust by scanning all diagnostics for the one that references the
   expected token (see `fix_encoding_fragile_assertion`).
5. **Emit** `patch_{i}.diff` (git-style unified diff, 3-line context) and
   **apply** with `git apply`. Each patch = one logical fix.
6. **Validate** the deliverables reopen and pass invariants.

## End-to-end entry point

The first runnable block below is the complete procedure. Adapt only the
input/output paths (repo root, JDK, reason file) to the current instance.

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-java-build-fix/scripts")
from utils import run_build_fix, validate_deliverables

REPO = "/home/travis/build/failed/google/auto"
JDK = "oraclejdk7"  # from .travis.yml jdk: section
REASON = "/home/travis/build/failed/failed_reasons.txt"

result = run_build_fix(REPO, jdk=JDK, reason_file=REASON)
print("patches:", [p["diff"] for p in result["patches"]])
print("applied:", result["applied"])

ok, problems = validate_deliverables(REPO, reason_file=REASON)
print("valid:", ok, problems)
assert ok, problems
```

`run_build_fix` writes `failed_reasons.txt`, emits `patch_{i}.diff` into the
repo root, and applies them. `validate_deliverables` reopens the deliverables
and fails closed if the reason file is missing, any diff is malformed, or the
fragile assertion remains in the tree.

## Utility functions (scripts/utils.py)

- `run(cmd, cwd, env, timeout)` — run a shell command, return (rc, text).
- `find_repo_root(start)` — git toplevel.
- `extract_build_command(travis_yml)` — the `mvn ...` command from `script:`.
- `find_pom_reference(cmd)` — the `-f <pom>` target.
- `check_pom_resolves(repo_root, pom_ref)` — case-sensitive existence check.
- `parse_reactor_summary(log)` / `first_failing_module(log)` — reactor status.
- `extract_test_failures(log)` — failed test descriptors.
- `find_non_ascii(path)` — lines with non-ASCII bytes.
- `make_unified_diff(old, new, old_path, new_path)` — git-style diff string.
- `validate_diff(diff_text)` — well-formedness (headers, hunk counts, prefixes).
- `apply_diff(repo_root, diff_path)` — `git apply --check` then `git apply`.
- `fix_encoding_fragile_assertion(test_file)` — robustify an index-based
  diagnostic assertion; returns (old, new, changed).
- `diagnose(repo_root, travis_yml, jdk, build_log)` — full diagnosis dict.
- `run_build_fix(repo_root, ...)` — end-to-end orchestration.
- `validate_deliverables(repo_root, reason_file)` — invariant validator.

## Notes

- Import via `sys.path.insert(0, ".../scripts")` then `from utils import ...`
  (the skill directory uses a hyphen and is not a valid package name).
- Derive tokens, JDK, and POM from runtime inputs; never hard-code
  instance-specific values in the skill.
- Keep patches minimal and targeted; do not replace whole files when a few
  lines change.
