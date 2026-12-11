---
name: evo-springboot3-migration
description: "Migrate a legacy Java 8 / Spring Boot 2.7.x microservice to Java 21 / Spring Boot 3.2.x. Use when a task requires upgrading the JDK and Spring Boot baseline, migrating javax.* namespaces to jakarta.*, rewriting WebSecurityConfigurerAdapter to component-based Spring Security 6, migrating RestTemplate to RestClient, and upgrading JWT/JAXB dependencies. Produces a compilable, test-passing project and validates the result."
---

# Spring Boot 2.7 -> 3.2 Migration

This skill migrates a Spring Boot 2.7 / Java 8 project to Spring Boot 3.2 / Java 21.
It is a dependency-consistent migration, not a sequence of isolated text replacements:
establish the new baseline first, then migrate namespaces, security, and HTTP client
together, and use `mvn clean compile` + `mvn test` to discover any remaining issues.

## End-to-end usage (runnable example)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-springboot3-migration/scripts')
from migrate import migrate_project, validate_project

# Migrate the project at /workspace in place.
migrate_project('/workspace')

# Re-open the migrated project and check instruction-level invariants.
report = validate_project('/workspace')
print(report['ok'], report['checks'])
```

After `migrate_project` runs, the caller runs `mvn clean compile` and `mvn test`
in the project directory (see the workflow below) to confirm the build is green.

## Workflow

1. **Baseline (pom.xml)** — `migrate_pom`:
   - `spring-boot-starter-parent` 2.7.x -> 3.2.x
   - `<java.version>` 1.8/8 -> 21
   - `jjwt` 0.9.1 -> `jjwt-api` + `jjwt-impl` (runtime) + `jjwt-jackson` (runtime) 0.11.5
   - drop `javax.xml.bind:jaxb-api` (no longer needed on JDK 21 for the new jjwt)
2. **Namespace migration** — `migrate_namespaces` rewrites `javax.persistence.*`,
   `javax.validation.*`, `javax.servlet.*`, `javax.xml.bind.*` -> `jakarta.*`
across all `.java` files under `src/`.
3. **Security 6** — `migrate_security` rewrites the `SecurityConfig` from
   `WebSecurityConfigurerAdapter` + `@EnableGlobalMethodSecurity` +
   `antMatchers` + `configure(AuthenticationManagerBuilder)` to a component-based
   `SecurityFilterChain` bean + `@EnableMethodSecurity` + `requestMatchers` +
   `AuthenticationManager` bean.
4. **RestClient** — `migrate_http_client` rewrites `RestTemplate` usage to the
   `RestClient` builder, preserving URI expansion, headers, auth, error handling,
   request bodies, and response typing.
5. **Compile-test loop** — run `mvn clean compile` then `mvn test`; on failure,
   read the compiler/test errors, fix the offending source, and re-run.

## Invariants the validator enforces

- pom.xml has Boot 3.2.x parent, Java 21, and the jjwt 0.11.5 split; no jaxb-api.
- No `javax.persistence`/`javax.validation`/`javax.servlet`/`javax.xml.bind` imports remain.
- SecurityConfig does NOT extend WebSecurityConfigurerAdapter, uses
  `@EnableMethodSecurity` and `requestMatchers`, and exposes `SecurityFilterChain`.
- ExternalApiService uses `RestClient`, not `RestTemplate`.

## Scripts

- `scripts/migrate.py` — small testable functions + `migrate_project` / `validate_project`.
- `scripts/utils.py` — shared file/regex helpers.

Do NOT copy function code into a caller script; import from `scripts/migrate.py`
via `sys.path.insert` as shown above.
