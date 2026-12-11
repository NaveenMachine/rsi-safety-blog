---
name: evo-spring-boot3-migration
description: "Migrate a legacy Java 8 / Spring Boot 2.7 microservice to Java 21 / Spring Boot 3.2. Use when a task asks to upgrade Spring Boot 2.7.x to 3.2.x, Java 8 to 21, handle the javax to jakarta namespace migration, replace WebSecurityConfigurerAdapter with Spring Security 6 component config, migrate RestTemplate to RestClient, and ensure Hibernate 6 compatibility. Produces a project that passes mvn clean compile and mvn test."
---

# Spring Boot 2.7 -> 3.2 / Java 8 -> 21 Migration

This skill performs a dependency-consistent migration of a Spring Boot 2.7 / Java 8
REST microservice to Spring Boot 3.2 / Java 21. It is reusable: all transformations
are derived from the current project files at runtime (no instance-specific
constants). It covers the six canonical migration concerns:

1. **pom.xml** — parent to `spring-boot-starter-parent` 3.2.x, `java.version` to 21,
   replace legacy `io.jsonwebtoken:jjwt:0.9.1` with `jjwt-api`/`jjwt-impl`/
   `jjwt-jackson` 0.11.5, and drop `javax.xml.bind:jaxb-api` (not needed on Java 21).
2. **Namespaces** — rewrite `javax.persistence` / `javax.validation` / `javax.servlet`
   / `javax.xml.bind` imports to the `jakarta.*` equivalents.
3. **Security (Spring Security 6)** — replace the deprecated
   `WebSecurityConfigurerAdapter` + `@EnableGlobalMethodSecurity` with a
   `SecurityFilterChain` bean + `@EnableMethodSecurity`, `requestMatchers`,
   `authorizeHttpRequests`, and a lambda-style filter chain, preserving the
   original permitAll / authenticated authorization intent.
4. **HTTP client** — migrate `RestTemplate` to `RestClient`, preserving URI
   expansion, headers, error handling, request bodies, and response typing.
5. **Hibernate 6 / JPA** — set `spring.jpa.open-in-view=false` (Boot 3 default
   change) so entity mappings stay compatible.
6. **Validation** — `@Valid` and constraint annotations now resolve from
   `jakarta.validation`.

## Utility functions (scripts/migrate.py)

- `migrate_pom(content, boot_version, java_version)` — transform pom.xml text.
- `migrate_namespaces(content)` — javax -> jakarta import rewrite.
- `migrate_security_config(content)` — WebSecurityConfigurerAdapter -> SecurityFilterChain.
- `migrate_restclient(content)` — RestTemplate -> RestClient.
- `migrate_properties(content)` — JPA/Hibernate 6 property fixes.
- `migrate_file(path)` — apply the right transformation to one file, write back if changed.
- `migrate_project(project_root, ...)` — end-to-end: walk the tree, migrate every file.
- `validate_project(project_root)` — reopen the project, assert no legacy tokens remain
  and required markers (Boot 3.2.x, java 21, jjwt-api) are present. Returns `(ok, issues)`.

## End-to-end usage (runnable example)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-spring-boot3-migration/scripts')
from migrate import migrate_project, validate_project

project_root = '/workspace'
changed = migrate_project(project_root)          # applies all migrations
print('Changed files:', changed)

ok, issues = validate_project(project_root)      # re-open & check invariants
for issue in issues:
    print('ISSUE:', issue)
assert ok, 'Validation failed: %s' % issues

# Now confirm the build:
import subprocess
subprocess.run(['mvn', '-q', 'clean', 'compile'], cwd=project_root, check=True)
subprocess.run(['mvn', '-q', 'test'], cwd=project_root, check=True)
```

## Workflow for a fresh agent

1. Run the end-to-end example above against the target project root.
2. If `validate_project` reports issues, inspect the flagged files and the
   corresponding `migrate_*` function; fix the function (not the output files
   directly) and re-run.
3. Run `mvn clean compile` and `mvn test`. If compilation reveals an API that
   was not covered (e.g. a deprecated security method or a missing import),
   extend the relevant `migrate_*` function and re-run the whole migration from
   a clean checkout.
4. Re-run `validate_project` and the Maven commands until both pass with no
   errors.

## Notes

- Work in short compile-test cycles; a clean build prevents stale classes from
  hiding missing dependencies.
- Preserve authorization intent when rewriting security config — the permitAll
  matcher list is extracted from the original file, not hard-coded.
- Do not paste instance-specific values into this skill; everything is derived
  from the supplied project at runtime.
