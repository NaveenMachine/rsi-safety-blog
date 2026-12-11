---
name: evo-maven-build-fix
description: "Diagnose and fix a failing Maven multi-module Java build (e.g. a BugSwarm / Travis CI artifact). Use when a task asks to find why a `mvn` build fails, write the root-cause analysis, produce a git/GNU unified diff patch, and apply it so the build passes. Handles JDK selection, reactor-summary parsing, invoker integration-test failures, and missing test-scope dependencies (e.g. guava vs guava-testlib)."
---

# Maven Multi-Module Build Fix

Diagnose a failing Maven build from a repository checkout, write the root-cause
analysis, produce a minimal unified-diff patch, apply it, and verify the build
passes under the *active* CI build command.

## When to use
- A Java repo's `mvn` build fails and you must fix code or build configuration.
- The failure is in a downstream module (cascading "cannot find symbol"), an
  integration test (maven-invoker-plugin), or a dependency-resolution problem
  (e.g. `com.sun:tools` / `tools.jar` missing on a modern JDK).
- You must emit `patch_{i}.diff` files in git/GNU unified format and apply them.

## Workflow (high level)
1. **Discover the active build entry point.** Read `.travis.yml` (or the CI
   script). The `script` section is authoritative for *what must pass*; the
   `install` section only warms the local repo. Extract the exact `mvn` command
   and the `-f <pom>` it references. Do NOT copy filenames from the background
   doc — read the real file.
2. **Pick the right JDK.** Many old projects depend on `com.sun:tools`
   (`tools.jar`), which only exists in JDK <= 8. Match the JDK the CI targets
   (e.g. `oraclejdk7`/`openjdk7`). `utils.pick_jdk_for_build` scores installed
   JDKs against the `.travis.yml` `jdk:` list and prefers one with `tools.jar`.
3. **Reproduce.** Run the exact build command under the chosen JDK, capture the
   log. Confirm the failure.
4. **Diagnose the root cause, not the symptom.** Parse the Reactor Summary to
   find the *first* failing module. For invoker ITs, the real error is in the
   streamed IT log (look for `COMPILATION ERROR`, `cannot find symbol`).
5. **Minimal in-scope fix.** Do not edit the CI script to skip a real failure.
   If a test file imports guava core classes (`com.google.common.base/collect/...`)
   but the IT pom only has `guava-testlib`, add a `com.google.guava:guava`
   test dependency. Each logical fix = one diff file.
6. **File-reference integrity.** Verify every `-f <file>` argument in the CI
   scripts resolves to an existing file in the repo. An unresolved reference
   (e.g. `build.pom.xml` when only `build-pom.xml` is tracked) causes an early
   "Non-readable POM" failure. `utils.check_file_references(repo, travis_yml)`
   returns unresolved refs. NOTE: per the scope-of-build-fixes principle, prefer
   fixing the project configuration (pom, source) over editing the CI build
   script. Only edit the build script if the file reference itself is the bug
   AND the script step (not just install) is affected.
7. **Emit + apply the diff.** Write `patch_{i}.diff` (git-style, `a/`+`b/`),
   apply with `git apply` / `patch -p1`, then **re-run the same command** to
   verify end-to-end.

## Run the end-to-end procedure

The first block is a complete, runnable fresh-agent example. It imports the
skill's helpers via `sys.path`, calls the end-to-end entry point, and validates
the result. Adapt only the two paths (repo, output dir).

```python
import sys, json
sys.path.insert(0, "/app/environment/skills/evo-maven-build-fix/scripts")
import run as mvnfix

REPO = "/home/travis/build/failed/google/auto"

report = mvnfix.end_to_end(REPO)  # patches -> <REPO>/patch_{i}.diff
problems = mvnfix.validate(REPO, report)
print("status:", report["status"])
print("jdk:", report["jdk_home"])
print("build cmd:", report["build_cmd"])
print("it pom fixed:", report.get("it_pom"))
print("diff:", report.get("diff_path"))
print("verify summary:", report.get("verify_summary"))
print("validation problems:", problems)
```

`end_to_end` reproduces the failure, diagnoses it, applies the minimal fix,
writes `patch_1.diff`, and re-runs the build to verify. `validate` reopens the
deliverable state and fails closed if the build still fails or the pom/diff are
incomplete.

## Helper API (scripts/utils.py)
- `run(cmd, cwd, env, timeout)` -> `(exit_code, output)`
- `find_jdks()` -> `{label: java_home}` for `/usr/lib/jvm/*`
- `jdk_has_tools_jar(java_home)` -> bool
- `pick_jdk_for_build(travis_yml, jdks)` -> `(label, java_home)`
- `extract_build_command(travis_yml, section="script")` -> `[cmd, ...]`
- `extract_pom_ref(cmd)` -> the `-f <pom>` argument or None
- `parse_reactor_summary(log)` -> `{module: STATUS}` in reactor order
- `extract_compile_errors(log)` -> `[(file, line, col, msg), ...]`
- `missing_symbols(log)` -> `set(symbol_names)`
- `find_missing_guava_imports(repo, java_files)` -> `set(FQN)`
- `pom_declares_artifact(pom, artifact_id, group_id=None)` -> bool
- `add_dependency_to_pom(pom, g, a, v, scope=None, anchor_artifact=None)` -> changed
- `check_file_references(repo, travis_yml)` -> [(cmd, missing_file), ...]
- `make_diff(repo, before, after, relpath)` -> git-style unified diff

## Notes / invariants
- Diffs are generated against the *actual* current file state with 3 lines of
  context, so `git apply` / `patch -p1` succeed.
- Never hard-code a current-instance version, path, or answer; derive them at
  runtime from the repo and its CI config.
- The build script is the CI contract — fix the code/config to satisfy it.
