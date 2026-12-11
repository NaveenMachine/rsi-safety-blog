---
name: evo-java-maven-build-fix
description: "Diagnose a failing Java/Maven (Travis CI / BugSwarm) build, identify the root cause (e.g. a missing dependency in an integration-test module), and produce + apply a standard unified diff that fixes it. Use when a task asks to fix build errors in a Java repo, write the analysis to failed_reasons.txt, emit patch_{i}.diff files, and apply them."
---

# Java / Maven Build-Fix Skill

Fixes a failing Maven build by (1) reading the CI build log to find the real
root cause (not the first cascading error), (2) locating the exact module and
file that needs a change, (3) generating a standard unified diff, (4) applying it
with `git apply`, and (5) validating the deliverables.

## When the root cause is a missing dependency

A very common BugSwarm failure: an integration-test (maven-invoker) module's
test sources import a `com.google.common.*` symbol (e.g. `MoreObjects`), but the
module's `pom.xml` declares no direct `guava` dependency. The main artifact jar
is shaded (its `com.google` classes are relocated to `autovalue.shaded.com.google`),
so the symbol is not on the IT classpath and compilation fails with
`cannot find symbol: class MoreObjects`. The minimal fix is to add a `guava`
`<dependency>` (test scope) to that IT module's `pom.xml`, using the Guava
version already used by the reactor (the `guava.version` property) or the
highest version present in the local `~/.m2` repository.

## End-to-end entry point

`scripts/run.py` orchestrates everything and derives all values from the
supplied inputs at runtime (no instance answer values are hard-coded).

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-java-maven-build-fix/scripts')
import run

result = run.end_to_end(
    repo_root='/home/travis/build/failed/google/auto',
    log_path='/home/travis/build/101506036-orig.log',
    reasons_out='/home/travis/build/failed/failed_reasons.txt',
    patch_out='/home/travis/build/failed/google/auto/patch_1.diff',
    m2_root='/home/travis/.m2',
)
print(result['it_module'], result['symbol'], result['version'])
problems = run.validate_deliverable(
    repo_root='/home/travis/build/failed/google/auto',
    patch_path='/home/travis/build/failed/google/auto/patch_1.diff',
    reasons_path='/home/travis/build/failed/failed_reasons.txt',
)
assert not problems, problems
print('OK')
```

Or as a CLI:

```bash
python3 /app/environment/skills/evo-java-maven-build-fix/scripts/run.py \
  --repo /home/travis/build/failed/google/auto \
  --log /home/travis/build/101506036-orig.log \
  --reasons-out /home/travis/build/failed/failed_reasons.txt \
  --patch-out /home/travis/build/failed/google/auto/patch_1.diff \
  --m2 /home/travis/.m2
```

## Helper functions (scripts/utils.py)

- `make_unified_diff(old, new, old_label, new_label, context=3)` — git-style diff.
- `validate_unified_diff(diff_text)` — structural well-formedness check.
- `extract_error_symbols(log_text)` — pull `cannot find symbol` / `package X does not exist` details.
- `add_dependency_to_pom(pom, gid, aid, version, scope)` — idempotent Maven dependency insertion.
- `apply_patch(repo_root, diff)` — `git apply --check` then `git apply`.

## Workflow

1. Read the CI log. The *first* `[ERROR]` may be a cascade; find the
   `The following builds failed:` block / `Reactor Summary` to identify the
   real failing module and phase (here: maven-invoker `integration-test`).
2. Locate the IT module directory (`src/it/<module>` with a `pom.xml`).
3. Find the missing `com.google.common.*` import in the IT test sources.
4. Add the matching `guava` test dependency to that `pom.xml`.
5. Generate the unified diff (path relative to repo root), validate, and `git apply`.
6. Confirm the build command from `.travis.yml` now passes (re-run the exact
   `mvn ... verify` invocation if time permits).

## Notes

- Keep patches minimal and targeted to the specific error.
- Diff paths are relative to the repo root and use `a/`/`b/` prefixes.
- Never alter the CI build script to suppress the failure; fix the code/config.
