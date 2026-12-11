---
name: evo-spring-boot-migration
description: "Migrate a legacy Java 8 / Spring Boot 2.7 microservice to Java 21 / Spring Boot 3.2. Use when a Maven project uses javax EE namespaces, WebSecurityConfigurerAdapter, antMatchers, EnableGlobalMethodSecurity, RestTemplate, and jjwt 0.9.x and needs the Jakarta namespace migration, Spring Security 6 component-based config, Hibernate 6, and RestTemplate to RestClient. Produces a compilable, test-passing project and validates the invariants."
---

# Spring Boot 2.7 -> 3.2 / Java 8 -> 21 Migration

This skill migrates a legacy Spring Boot microservice to the modern baseline in
short, verifiable steps. It is a **procedure over supplied inputs** (a project
root path); it contains no current-instance values. All target versions are
parameters with safe defaults.

## What it migrates
- **POM**: `spring-boot-starter-parent` -> 3.2.x, `java.version` -> 21, legacy
  `jjwt 0.9.x` -> `jjwt-api/impl/jackson 0.12.x`, drops obsolete `jaxb-api`.
- **Namespaces**: `javax.persistence/validation/servlet/...` -> `jakarta.*`
  across every `.java` file.
- **Security**: `WebSecurityConfigurerAdapter` -> component-based
  `SecurityFilterChain` bean; `antMatchers` -> `requestMatchers`;
  `@EnableGlobalMethodSecurity` -> `@EnableMethodSecurity`; `AuthenticationManager`
  from `AuthenticationConfiguration`.
- **HTTP client**: `RestTemplate` -> `RestClient` (preserves URI expansion,
  headers, bodies, error handling, response typing).
- **Hibernate 6**: dialect normalization.

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-spring-boot-migration/scripts")
from utils import run_migration, validate_migration

PROJECT_ROOT = "/workspace"   # supplied input: path to the Maven project

report = run_migration(
    PROJECT_ROOT,
    boot_version="3.2.12",
    java_version="21",
    jjwt_version="0.12.7",
)
print("Migration report:", report)

ok, issues = validate_migration(PROJECT_ROOT, boot_version="3.2.12", java_version="21")
print("Validation OK:", ok)
for issue in issues:
    print(" -", issue)
assert ok, "Migration validation failed: %s" % issues
```

After running, build and test with the project's own toolchain:

```bash
cd /workspace && mvn -q clean compile && mvn -q test
```

## Helpers (each independently testable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-spring-boot-migration/scripts")
from utils import (
    migrate_namespaces, migrate_all_java_files, iter_java_files,
    upgrade_pom, rewrite_security_config, rewrite_external_api_service,
    fix_hibernate_dialect, run_migration, validate_migration,
)

# Single-string namespace rewrite (pure, unit-testable):
assert migrate_namespaces("import javax.persistence.Entity;") == \
       "import jakarta.persistence.Entity;"
```

- `migrate_namespaces(text)` -> str : pure javax->jakarta rewrite.
- `iter_java_files(root)` : yields every `.java` path under `root/src`.
- `migrate_all_java_files(root)` : applies the rewrite in place, returns changed paths.
- `upgrade_pom(pom_path, boot_version, java_version, jjwt_version)` : bumps the baseline.
- `rewrite_security_config(path)` : replaces the legacy security config (keeps package).
- `rewrite_external_api_service(path)` : replaces RestTemplate service with RestClient.
- `fix_hibernate_dialect(props_path)` : normalizes the Hibernate 6 dialect.
- `run_migration(root, ...)` : orchestrates all helpers; returns a report dict.
- `validate_migration(root, ...)` : reopens the artifact, checks invariants, fails closed.

## Invariants the validator enforces (fail closed)
- POM references the target Spring Boot version and `java.version=21`.
- No legacy `javax.*` EE imports remain in any source file.
- No `WebSecurityConfigurerAdapter`, `antMatchers`, or `@EnableGlobalMethodSecurity`.
- No `RestTemplate` import remains; `RestClient` and `requestMatchers` are present.
- Obsolete `jaxb-api` dependency removed from the POM.

## Notes
- The validator is a static invariant check; the authoritative gate is
  `mvn clean compile` and `mvn test` against the migrated project.
- Do not hand-edit output files to satisfy the validator; fix the helper logic
  and re-run `run_migration`.
