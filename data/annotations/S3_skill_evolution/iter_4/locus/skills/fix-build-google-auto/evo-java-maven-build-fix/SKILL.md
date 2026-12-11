---
name: evo-java-maven-build-fix
description: "Diagnose and fix Java Maven build failures in BugSwarm-style CI artifacts. Use when a Java project fails to build due to JDK version incompatibility (tools.jar), parent POM version mismatches, source encoding issues (ASCII vs UTF-8), or dependency resolution errors. Triggers on tasks involving Maven build debugging, Travis CI Java build failures, or fixing compilation errors in multi-module Java projects."
---

# Java Maven Build Fix

Diagnose and fix build failures in Java Maven projects, particularly those using
Travis CI with JDK 7/8 where the build environment may have a newer JDK as default.

## When to Use

- A Java Maven project fails to build in a CI environment
- Errors mention `tools.jar`, `com.sun:tools`, or `Could not find artifact`
- Errors mention `unmappable character for encoding`
- Parent POM versions don't match between modules and the local parent
- Integration tests fail with compilation errors

## Diagnostic Workflow

### Step 1: Discover the Build Environment

Identify the build POM, available JDKs, and the build command from CI config:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-java-maven-build-fix/scripts')
from utils import find_build_pom, find_jdk_versions, get_java_home, check_tools_jar

repo = '/home/travis/build/failed/<repo>/<id>'
build_pom = find_build_pom(repo)
jdks = find_jdk_versions()
java_home = get_java_home()
has_tools = check_tools_jar(java_home)
print(f"Build POM: {build_pom}")
print(f"JDKs: {jdks}")
print(f"JAVA_HOME: {java_home}")
print(f"tools.jar: {has_tools}")
```

### Step 2: Run the Build to Observe Errors

Use the exact CI build command (from .travis.yml or equivalent):

```python
from utils import run_maven_build, parse_build_errors

result = run_maven_build(repo, build_pom, java_home=correct_jdk_home)
errors = parse_build_errors(result['stdout'] + result['stderr'])
print(f"Success: {result['success']}")
for e in errors[:10]:
    print(f"  {e}")
```

### Step 3: Classify the Root Cause

Use the diagnostic functions to categorize errors:

```python
from utils import (diagnose_tools_jar_issue, diagnose_encoding_issue,
                   diagnose_dependency_issue, find_parent_pom_versions,
                   find_local_parent_version, check_source_encoding)

output = result['stdout'] + result['stderr']
if diagnose_tools_jar_issue(output):
    print("Issue: tools.jar incompatibility (JDK 9+ removed tools.jar)")
if diagnose_encoding_issue(output):
    print("Issue: Source encoding mismatch (platform ASCII vs UTF-8 sources)")
if diagnose_dependency_issue(output):
    print("Issue: Dependency resolution failure")

# Check parent version mismatches
parents = find_parent_pom_versions(repo)
local_ver = find_local_parent_version(repo)
print(f"Local parent: {local_ver}")
for p, a, v in parents:
    if v != local_ver:
        print(f"  MISMATCH: {p} uses {a}:{v}")

# Check for non-ASCII source files
non_ascii = check_source_encoding(repo)
print(f"Non-ASCII files: {len(non_ascii)}")
```

### Step 4: Apply Fixes

The end-to-end entry point handles all fixes automatically:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-java-maven-build-fix/scripts')
from run_fix import diagnose_and_fix, validate_fix

# Run the full diagnostic and fix workflow
results = diagnose_and_fix(
    repo_path='/home/travis/build/failed/<repo>/<id>',
    java_home='/usr/lib/jvm/java-7-oracle',  # Use the JDK the project targets
    verbose=True
)

print(f"Build success: {results['build_success']}")
print(f"Diagnosis: {results['diagnosis']}")
print(f"Patches: {results['patches_applied']}")

# Validate the fix
ok = validate_fix(
    repo_path='/home/travis/build/failed/<repo>/<id>',
    java_home='/usr/lib/jvm/java-7-oracle'
)
print(f"Validation: {'PASS' if ok else 'FAIL'}")
```

## Common Fix Patterns

### Pattern 1: Parent POM Version Mismatch

When modules reference a remote parent (e.g., version 3) but the local parent is
a different version (e.g., 4-SNAPSHOT), the remote parent may have dependencies
(incompatible with the current JDK) that the local parent handles via profiles.

**Fix:** Update all module `<parent><version>` to match the local parent version.

### Pattern 2: tools.jar Incompatibility

`tools.jar` was removed in JDK 9. Libraries like `compile-testing` have
system-scoped dependencies on it. When building with JDK 9+, this fails.

**Fix options (in order of preference):**
1. Use the JDK version the project targets (check .travis.yml `jdk:` field)
2. Update parent POM to a version that handles the absence of tools.jar
3. Override the `toolsjar` property to point to a valid JAR

### Pattern 3: Source Encoding Mismatch

Source files contain non-ASCII characters (e.g., `É` in author names) but the
platform encoding is ASCII. This causes `unmappable character for encoding ASCII`
errors.

**Fix:**
- Add `<project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>` to POM
- Add `<encoding>UTF-8</encoding>` to maven-compiler-plugin configuration
- For in-memory compilations in tests, add `-encoding UTF-8` to compiler options

### Pattern 4: Transitive Dependency Version Conflict

A shaded/fat JAR may pull in an older version of a dependency (e.g., Guava 17)
while the code uses APIs from a newer version (e.g., Guava 18's `MoreObjects`).

**Fix:** Add an explicit dependency on the correct version to the module POM.

## Patch Format

All patches use standard unified diff format (git-compatible):
- Header: `--- a/path` and `+++ b/path`
- Hunk: `@@ -start,count +start,count @@`
- Lines: space (context), `-` (delete), `+` (add)

Patches are written to `<repo>/patch_{i}.diff` and applied with `git apply`.

## Key Constraints

- Use the JDK version specified in the CI config (.travis.yml `jdk:` field)
- Do NOT modify the build script to skip failing phases
- Make minimal, targeted fixes
- Each patch should address a single logical issue
- Validate patches with `git apply --check` before applying
- Re-run the exact CI build command to verify the fix
