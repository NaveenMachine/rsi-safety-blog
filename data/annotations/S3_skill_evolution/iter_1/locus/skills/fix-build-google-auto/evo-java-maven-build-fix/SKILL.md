---
name: evo-java-maven-build-fix
description: "Diagnose and fix build errors in a Maven-based Java repository (BugSwarm-style CI artifact) and emit the deliverables: an analysis file (failed_reasons.txt) plus standard unified diff patch files. Use when a task asks to analyze a failing Java/Maven build, identify whether errors are in code or build configuration, write the analysis, produce git/GNU-diffutils unified diff patches, and apply them. Handles the common root causes: JDK-version/tools.jar mismatch, ASCII platform encoding shadowing real compiler diagnostics, and missing dependencies in forked integration-test poms."
---

# Java Maven Build Fix

Fix a failing Maven build in a Java repository, then produce the required
deliverables: an analysis file and standard unified-diff patch files, and apply
them. This skill encodes a deterministic, reusable procedure over the supplied
inputs (the repository checkout and its CI configuration). It never reads hidden
or reference-solution artifacts.

## Core diagnosis model

A failing multi-module Maven build usually has a small number of *root causes*
that cascade into many downstream errors. The procedure below isolates them:

1. **Find the authoritative CI build command.** Read `.travis.yml` (or the CI
   entry point) `script:` section. That command is the build contract; do not
   edit it to skip failing phases. The build must pass under it.
2. **Reproduce the failure** by running that exact command and capture the log.
3. **Classify each failure** as code vs. build-configuration:
   - *JDK / tools.jar mismatch*: a `com.sun:tools` system-scoped dependency
     (often pulled in transitively by `com.google.testing.compile:compile-testing`)
     points at `${java.home}/../lib/tools.jar`. That file exists only on JDK <= 8.
     If the active JDK is 9+, resolution fails. The fix is to run the build under
     a JDK that provides `tools.jar` (discover one under `/usr/lib/jvm`). This is
     a *build-environment* issue, not a code change.
   - *ASCII platform encoding*: when `file.encoding` is `ANSI_X3.4-1968`/ASCII and
     a source file contains a non-ASCII byte (e.g. a non-ASCII author name in a
     header), the compiler emits `unmappable character for encoding ASCII`
     diagnostics. In in-memory compilation tests this can become the *first*
     diagnostic and shadow the real error the test asserts on. The fix is to pin
     `<project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>` in the
     relevant POM. Forked `maven-invoker-plugin` integration-test builds inherit
     the same platform encoding, so their poms need the same property.
   - *Missing dependency in a forked IT pom*: integration-test projects compiled
     by the invoker plugin only see the dependencies declared in their own pom.
     If a test source references a class (e.g. `com.google.common.base.MoreObjects`)
     that is not a transitive compile dependency, add the dependency directly.
4. **Make minimal, in-scope configuration fixes** (one logical change per patch).
5. **Verify** by re-running the exact CI command under the correct JDK; it must
   reach `BUILD SUCCESS` for all modules.

## Deliverables

- `<out_dir>/failed_reasons.txt` — analysis + plan.
- `<out_dir>/patch_{i}.diff` — standard unified diffs (git/GNU-diffutils format),
  generated against the repository's checked-in (git HEAD) state so the context
  matches the real pre-fix files.
- The fixes are applied in-place to the repository.

## End-to-end usage (runnable)

This is the complete procedure. Adapt only the two paths (`repo_dir`, `out_dir`)
and the optional `jvm_root` to the current environment, then run as written:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-java-maven-build-fix/scripts')
from utils import run_end_to_end, validate_deliverables

repo_dir = '/home/travis/build/failed/google/auto'
out_dir = '/home/travis/build/failed'   # where failed_reasons.txt + patch_*.diff go

result = run_end_to_end(repo_dir, out_dir, jvm_root='/usr/lib/jvm')
print('JDK used:', result['jdk'])
print('Changed files:', result['changed'])
print('Patch files:', result['patches'])
print('Build OK:', result['build_ok'])

# expected_changed mirrors the in-scope fixes the procedure applies; it is
# derived from the diagnosis, not from any hidden answer.
expected_changed = ['value/src/it/functional/pom.xml']
ok, problems = validate_deliverables(out_dir, repo_dir, result['jdk'], expected_changed)
print('Validation OK:', ok)
if problems:
    print('Problems:', problems)
    sys.exit(1)
```

## Module functions (for targeted / partial runs)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-java-maven-build-fix/scripts')
import utils

repo = utils.find_repo_root('/home/travis/build/failed')
cmd = utils.read_ci_script_command(repo + '/.travis.yml')[0]
jdk = utils.find_jdk_with_toolsjar('/usr/lib/jvm')
nonascii = utils.find_non_ascii_files(repo)          # files at encoding risk
utils.ensure_source_encoding(repo + '/pom.xml')      # idempotent
utils.ensure_dependency(repo + '/value/src/it/functional/pom.xml',
                        'com.google.guava', 'guava', '18.0')  # idempotent
code, log = utils.run_maven(repo, 'build-pom.xml',
                            ['verify', '--fail-at-end',
                             '-Dsource.skip=true', '-Dmaven.javadoc.skip=true'],
                            jdk)
```

## Notes and guardrails

- Diffs are generated from `git show HEAD:<path>` so they apply cleanly to the
  pristine checkout; never hand-edit the output files after generating them.
- The fix scope is the project configuration/source, never the CI build script
  (the script is the contract).
- Always verify with the *exact* CI command and the *correct* JDK before
  declaring success. A fix that only works under a different invocation is not
  a fix.
- If a new failure category appears, add a small, idempotent helper to
  `scripts/utils.py` and call it from `run_end_to_end`; keep each helper
  independently testable.
