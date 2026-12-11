---
name: evo-spring-boot3-migration
description: "Migrate a legacy Java 8 / Spring Boot 2.7 microservice to Java 21 / Spring Boot 3.2. Use when upgrading a Maven Spring project: javax to jakarta namespace migration, Spring Security 6 (WebSecurityConfigurerAdapter to SecurityFilterChain bean, EnableMethodSecurity, requestMatchers), RestTemplate to RestClient, jjwt 0.9 to 0.12, Hibernate 6, and validating with mvn clean compile and mvn test."
---

# Spring Boot 2.7 -> 3.2 / Java 8 -> 21 Migration

Migrate a legacy Spring Boot microservice to the Jakarta EE / Spring 6 stack.
Work in short compile-test cycles: apply the dependency baseline first, then
migrate namespaces and the deprecated security/HTTP-client APIs, then let the
compiler and tests surface any remaining incompatibilities.

## What the migration changes

1. **pom.xml** — parent `spring-boot-starter-parent` 2.7.x -> 3.2.x, `java.version`
   1.8 -> 21, `jjwt` 0.9.x -> 0.12.x (add `jjwt-jackson` runtime dep), drop the
   now-obsolete `jaxb-api` override.
2. **Namespaces** — `javax.persistence.*`, `javax.validation.*`, `javax.servlet.*`,
   `javax.xml.bind.*` -> `jakarta.*` across all source files.
3. **Spring Security 6** — `SecurityConfig` no longer extends
   `WebSecurityConfigurerAdapter`; expose a `SecurityFilterChain` bean, use
   `@EnableMethodSecurity` (not `@EnableGlobalMethodSecurity`),
   `requestMatchers(...)` (not `antMatchers(...)`), and lambda DSL.
4. **RestClient** — `ExternalApiService` uses `RestClient` instead of
   `RestTemplate`, preserving URI expansion, headers, bodies, and error handling.

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-spring-boot3-migration/scripts")
from migrate import migrate_project, validate_project

project_dir = "/workspace"
result = migrate_project(project_dir)          # pom + namespaces + security + restclient
ok, problems = validate_project(project_dir)   # fail-closed invariant check
print("migrated:", result)
print("validate ok:", ok, problems)
assert ok, problems
```

Then build and test from the project root:

```bash
cd /workspace && mvn clean compile
mvn test
```

## Importing individual helpers

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-spring-boot3-migration/scripts")
from migrate import (
    migrate_pom, apply_namespace_migration, migrate_namespaces,
    rewrite_security_config, rewrite_external_api_service,
    java_files, validate_project,
)
```

## Workflow

1. Run `migrate_project(project_dir)` — it is a reusable procedure over the
   supplied inputs (no instance constants baked in; base package and versions are
   parameters with sensible defaults).
2. Run `validate_project(project_dir)` — it reopens the artifact and fails closed
   if any `javax.*` EE namespace, `WebSecurityConfigurerAdapter`,
   `EnableGlobalMethodSecurity`, `antMatchers`, or `RestTemplate` remains.
3. Run `mvn clean compile` and `mvn test`. If the compiler reports an API that
   changed in Spring 6 / Hibernate 6, fix it **inside this skill's scripts** (or
   the generated template), re-run `migrate_project`, and rebuild. Never edit the
   output files by hand.

## Notes / gotchas

- Network access to Maven Central is required to download the 3.2.x parent and
  jjwt 0.12.x (the local `.m2` may only cache 2.7.x). The skill relies on the
  default repository.
- `jjwt` 0.12.x is API-incompatible with 0.9.x (`Jwts.builder()` is a
  `JwtBuilder`, `Jwts.parserBuilder()`). This project uses JWT only implicitly via
  the dependency; if JWT code is present, migrate its builder/parser calls too.
- Keep `@PreAuthorize` expressions and `@userSecurity` SpEL references intact —
  `@EnableMethodSecurity` preserves them.
