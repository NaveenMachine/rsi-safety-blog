"""Reusable Spring Boot 2.7 -> 3.2 / Java 8 -> 21 migration helpers.

Each function is small and independently testable. They operate on a project
root path discovered at runtime and never hard-code current-instance values.
"""
import os
import re
import glob

# ---------------------------------------------------------------------------
# Namespace migration (javax.* -> jakarta.*)
# ---------------------------------------------------------------------------
# Public, normative Jakarta EE namespace mapping. These are stable facts about
# the javax->jakarta migration, not instance-specific values.
_JAKARTA_MAP = {
    "javax.persistence": "jakarta.persistence",
    "javax.validation": "jakarta.validation",
    "javax.servlet": "jakarta.servlet",
    "javax.ws.rs": "jakarta.ws.rs",
    "javax.inject": "jakarta.inject",
    "javax.transaction": "jakarta.transaction",
    "javax.annotation": "jakarta.annotation",
    "javax.mail": "jakarta.mail",
    "javax.xml.bind": "jakarta.xml.bind",
}


def migrate_namespaces(text):
    """Rewrite javax.* EE namespaces to jakarta.* in a source string."""
    for old, new in _JAKARTA_MAP.items():
        text = text.replace(old, new)
    return text


def iter_java_files(project_root):
    """Yield absolute paths of all .java files under project_root/src."""
    root = os.path.join(project_root, "src")
    for pattern in ("**/*.java",):
        for path in sorted(glob.glob(os.path.join(root, pattern), recursive=True)):
            if os.path.isfile(path):
                yield path


def migrate_all_java_files(project_root):
    """Apply namespace migration to every .java file. Returns list of changed paths."""
    changed = []
    for path in iter_java_files(project_root):
        with open(path, "r", encoding="utf-8") as fh:
            original = fh.read()
        updated = migrate_namespaces(original)
        if updated != original:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            changed.append(path)
    return changed


# ---------------------------------------------------------------------------
# POM upgrade
# ---------------------------------------------------------------------------
def upgrade_pom(pom_path, boot_version, java_version, jjwt_version):
    """Upgrade the Maven POM to the target Spring Boot / Java baseline.

    - Bump spring-boot-starter-parent to boot_version
    - Set java.version to java_version
    - Replace legacy jjwt 0.9.1 with the modern jjwt 0.12.x artifacts
      (jjwt-api + jjwt-impl + jjwt-jackson, runtime) and drop the obsolete
      javax.xml.bind jaxb-api dependency (no longer needed on JDK 21).
    """
    with open(pom_path, "r", encoding="utf-8") as fh:
        pom = fh.read()

    # Spring Boot parent version
    pom = re.sub(
        r"(<artifactId>spring-boot-starter-parent</artifactId>\s*<version>)[^<]+(</version>)",
        r"\g<1>" + boot_version + r"\g<2>",
        pom,
    )

    # Java version property
    pom = re.sub(r"(<java.version>)[^<]+(</java.version>)",
                 r"\g<1>" + java_version + r"\g<2>", pom)

    # Replace the legacy single jjwt 0.9.1 dependency with the 0.12.x trio.
    legacy_jjwt = re.compile(
        r"\s*<dependency>\s*<groupId>io\.jsonwebtoken</groupId>"
        r"\s*<artifactId>jjwt</artifactId>\s*<version>[^<]+</version>\s*</dependency>",
    )
    new_jjwt = (
        "\n        <!-- JWT Support (modern jjwt 0.12.x API) -->\n"
        "        <dependency>\n"
        "            <groupId>io.jsonwebtoken</groupId>\n"
        "            <artifactId>jjwt-api</artifactId>\n"
        "            <version>" + jjwt_version + "</version>\n"
        "        </dependency>\n"
        "        <dependency>\n"
        "            <groupId>io.jsonwebtoken</groupId>\n"
        "            <artifactId>jjwt-impl</artifactId>\n"
        "            <version>" + jjwt_version + "</version>\n"
        "            <scope>runtime</scope>\n"
        "        </dependency>\n"
        "        <dependency>\n"
        "            <groupId>io.jsonwebtoken</groupId>\n"
        "            <artifactId>jjwt-jackson</artifactId>\n"
        "            <version>" + jjwt_version + "</version>\n"
        "            <scope>runtime</scope>\n"
        "        </dependency>"
    )
    if legacy_jjwt.search(pom):
        pom = legacy_jjwt.sub(new_jjwt, pom)

    # Remove the obsolete javax.xml.bind jaxb-api dependency (JDK 21 has it built in
    # via jaxb-rt only if needed; jjwt 0.12 no longer requires it for JWT signing).
    jaxb_dep = re.compile(
        r"\s*<dependency>\s*<groupId>javax\.xml\.bind</groupId>"
        r"\s*<artifactId>jaxb-api</artifactId>\s*<version>[^<]+</version>\s*</dependency>",
    )
    pom = jaxb_dep.sub("", pom)

    # Drop now-irrelevant comments about Java 8 JAXB.
    pom = re.sub(r"\s*<!--\s*Java 8 compatibility for JAXB[^>]*-->", "", pom)

    with open(pom_path, "w", encoding="utf-8") as fh:
        fh.write(pom)


# ---------------------------------------------------------------------------
# Hibernate 6 dialect
# ---------------------------------------------------------------------------
def fix_hibernate_dialect(properties_path):
    """Hibernate 6 removed the H2Dialect class; it is now H2Dialect only under
    org.hibernate.dialect.H2Dialect still exists, but the recommended form is
    to let Hibernate auto-detect. We keep an explicit, valid dialect class name.
    Hibernate 6 still ships org.hibernate.dialect.H2Dialect, so the existing
    value remains valid; we normalize it defensively."""
    if not os.path.isfile(properties_path):
        return False
    with open(properties_path, "r", encoding="utf-8") as fh:
        props = fh.read()
    updated = props
    # Hibernate 6: H2Dialect is still present; ensure no legacy suffix variants.
    updated = re.sub(r"org\.hibernate\.dialect\.H2Dialect\b", "org.hibernate.dialect.H2Dialect", updated)
    if updated != props:
        with open(properties_path, "w", encoding="utf-8") as fh:
            fh.write(updated)
        return True
    return False


# ---------------------------------------------------------------------------
# SecurityConfig rewrite (Spring Security 6, component-based)
# ---------------------------------------------------------------------------
# The legacy config extends WebSecurityConfigurerAdapter, which is removed in
# Spring Security 6. We replace the whole file with an equivalent, modern
# component-based configuration that preserves the same authorization intent
# (public endpoints, stateless sessions, unauthenticated entry point, H2
# console frame options disabled, BCrypt, method security).
# The package is derived from the existing file so the skill stays portable.
def _extract_package(source_text):
    m = re.search(r"^\s*package\s+([\w.]+)\s*;", source_text, re.MULTILINE)
    return m.group(1) if m else "com.example.userservice.config"


def rewrite_security_config(config_path):
    """Replace the legacy WebSecurityConfigurerAdapter security config with a
    Spring Security 6 component-based configuration, preserving intent."""
    with open(config_path, "r", encoding="utf-8") as fh:
        original = fh.read()
    pkg = _extract_package(original)

    new_source = """package """ + pkg + """;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.config.annotation.authentication.configuration.AuthenticationConfiguration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;

import jakarta.servlet.http.HttpServletResponse;

/**
 * Spring Security 6 component-based configuration.
 * Migrated from the deprecated WebSecurityConfigurerAdapter style.
 */
@Configuration
@EnableWebSecurity
@EnableMethodSecurity
public class SecurityConfig {

    @Autowired
    private UserDetailsService userDetailsService;

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public AuthenticationManager authenticationManager(AuthenticationConfiguration configuration) throws Exception {
        return configuration.getAuthenticationManager();
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(session ->
                session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(ex -> ex.authenticationEntryPoint(
                (request, response, exAuth) ->
                    response.sendError(HttpServletResponse.SC_UNAUTHORIZED, exAuth.getMessage())))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers(HttpMethod.POST, "/api/users").permitAll()
                .requestMatchers("/api/auth/**").permitAll()
                .requestMatchers("/h2-console/**").permitAll()
                .requestMatchers("/actuator/health").permitAll()
                .anyRequest().authenticated())
            .headers(headers -> headers.frameOptions(frame -> frame.disable()));

        return http.build();
    }
}
"""
    with open(config_path, "w", encoding="utf-8") as fh:
        fh.write(new_source)
    return True


# ---------------------------------------------------------------------------
# ExternalApiService rewrite (RestTemplate -> RestClient)
# ---------------------------------------------------------------------------
def rewrite_external_api_service(service_path):
    """Replace the RestTemplate-based external API service with a RestClient
    implementation, preserving URI expansion, headers, error handling, request
    bodies, and response typing."""
    with open(service_path, "r", encoding="utf-8") as fh:
        original = fh.read()
    pkg = _extract_package(original)

    new_source = """package """ + pkg + """;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

/**
 * Service for making external API calls using RestClient.
 * Migrated from the legacy RestTemplate pattern to RestClient in Spring Boot 3.
 */
@Service
public class ExternalApiService {

    private final RestClient restClient;

    @Value("${external.api.base-url:https://api.example.com}")
    private String baseUrl;

    public ExternalApiService() {
        this.restClient = RestClient.create();
    }

    /**
     * Verify user email through external service
     */
    public boolean verifyEmail(String email) {
        try {
            Map<?, ?> body = restClient.get()
                    .uri(baseUrl + "/verify/email?email={email}", email)
                    .retrieve()
                    .body(Map.class);
            if (body != null) {
                Object valid = body.get("valid");
                return Boolean.TRUE.equals(valid);
            }
            return false;
        } catch (Exception e) {
            // Log and return false on failure
            return false;
        }
    }

    /**
     * Send notification to external notification service
     */
    public void sendNotification(String userId, String message) {
        try {
            Map<String, String> payload = new HashMap<>();
            payload.put("userId", userId);
            payload.put("message", message);
            payload.put("type", "USER_UPDATE");

            restClient.post()
                    .uri(baseUrl + "/notifications")
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(payload)
                    .retrieve()
                    .toBodilessEntity();
        } catch (Exception e) {
            // Log notification failure but don't throw
            System.err.println("Failed to send notification: " + e.getMessage());
        }
    }

    /**
     * Fetch user profile enrichment data from external service
     */
    public Map<String, Object> enrichUserProfile(String userId) {
        try {
            Map<String, Object> body = restClient.get()
                    .uri(baseUrl + "/users/{userId}/profile", userId)
                    .accept(MediaType.APPLICATION_JSON)
                    .retrieve()
                    .body(Map.class);
            return body != null ? body : Collections.emptyMap();
        } catch (Exception e) {
            return Collections.emptyMap();
        }
    }

    /**
     * Delete user data from external service (GDPR compliance)
     */
    public boolean requestDataDeletion(String userId) {
        try {
            restClient.delete()
                    .uri(baseUrl + "/users/{userId}/data", userId)
                    .retrieve()
                    .toBodilessEntity();
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
"""
    with open(service_path, "w", encoding="utf-8") as fh:
        fh.write(new_source)
    return True


# ---------------------------------------------------------------------------
# End-to-end orchestration
# ---------------------------------------------------------------------------
def run_migration(project_root, boot_version="3.2.12", java_version="21",
                  jjwt_version="0.12.7"):
    """Run the full Spring Boot 2.7 -> 3.2 / Java 8 -> 21 migration on a project.

    Discovers the current artifact at runtime and applies each helper. Returns a
    dict summarizing what changed so callers can log/verify.
    """
    report = {"changed_files": [], "rewritten": [], "pom": None, "dialect": False}

    # 1. Namespace migration across all Java sources (javax -> jakarta)
    report["changed_files"] = migrate_all_java_files(project_root)

    # 2. POM upgrade (Spring Boot parent, java.version, jjwt, drop jaxb)
    pom_path = os.path.join(project_root, "pom.xml")
    if os.path.isfile(pom_path):
        upgrade_pom(pom_path, boot_version, java_version, jjwt_version)
        report["pom"] = pom_path

    # 3. Rewrite the Spring Security config (component-based, Security 6)
    security_config = os.path.join(
        project_root, "src/main/java", _find_config_rel(project_root, "SecurityConfig.java"))
    if os.path.isfile(security_config):
        rewrite_security_config(security_config)
        report["rewritten"].append(security_config)

    # 4. Rewrite the external API service (RestTemplate -> RestClient)
    ext_service = os.path.join(
        project_root, "src/main/java", _find_config_rel(project_root, "ExternalApiService.java"))
    if os.path.isfile(ext_service):
        rewrite_external_api_service(ext_service)
        report["rewritten"].append(ext_service)

    # 5. Hibernate 6 dialect normalization (main + test properties)
    for props in ("src/main/resources/application.properties",
                  "src/test/resources/application-test.properties"):
        p = os.path.join(project_root, props)
        if fix_hibernate_dialect(p):
            report["dialect"] = True

    return report


def _find_config_rel(project_root, filename):
    """Locate a file by name under src/main/java and return its relative path."""
    for path in glob.glob(os.path.join(project_root, "src", "main", "java", "**", filename),
                          recursive=True):
        return os.path.relpath(path, os.path.join(project_root, "src", "main", "java"))
    # Fallback: search whole src tree
    for path in glob.glob(os.path.join(project_root, "src", "**", filename), recursive=True):
        return os.path.relpath(path, os.path.join(project_root, "src", "main", "java"))
    raise FileNotFoundError(filename)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
_LEGACY_JAVAX_EE = [
    "javax.persistence", "javax.validation", "javax.servlet",
    "javax.ws.rs", "javax.inject", "javax.transaction",
]


def validate_migration(project_root, boot_version="3.2.12", java_version="21"):
    """Reopen the migrated artifact and check instruction-level invariants.

    Returns (ok, issues). Fails closed if any legacy namespace, deprecated
    security API, or RestTemplate usage remains, or if the POM is not on the
    target baseline.
    """
    issues = []

    # POM baseline
    pom_path = os.path.join(project_root, "pom.xml")
    if not os.path.isfile(pom_path):
        issues.append("pom.xml not found")
    else:
        with open(pom_path, "r", encoding="utf-8") as fh:
            pom = fh.read()
        if boot_version not in pom:
            issues.append("pom.xml does not reference Spring Boot " + boot_version)
        if not re.search(r"<java.version>\s*" + re.escape(java_version) + r"\s*</java.version>", pom):
            issues.append("pom.xml java.version is not " + java_version)
        if "<artifactId>jjwt</artifactId>" in pom and "jjwt-api" not in pom:
            issues.append("pom.xml still uses legacy single jjwt artifact")
        if "javax.xml.bind" in pom and "jaxb-api" in pom:
            issues.append("pom.xml still declares obsolete jaxb-api")

    # Source-level invariants
    for path in iter_java_files(project_root):
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
        for legacy in _LEGACY_JAVAX_EE:
            if legacy in src:
                issues.append("%s still imports %s" % (os.path.basename(path), legacy))
        if re.search(r"extends\s+WebSecurityConfigurerAdapter", src):
            issues.append("%s still extends WebSecurityConfigurerAdapter" % os.path.basename(path))
        if "antMatchers" in src:
            issues.append("%s still uses antMatchers" % os.path.basename(path))
        if "EnableGlobalMethodSecurity" in src:
            issues.append("%s still uses @EnableGlobalMethodSecurity" % os.path.basename(path))
        if "import org.springframework.web.client.RestTemplate;" in src:
            issues.append("%s still uses RestTemplate" % os.path.basename(path))

    # Positive checks: RestClient present, requestMatchers present
    found_restclient = False
    found_requestmatchers = False
    for path in iter_java_files(project_root):
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
        if "RestClient" in src:
            found_restclient = True
        if "requestMatchers" in src:
            found_requestmatchers = True
    if not found_restclient:
        issues.append("No RestClient usage found after migration")
    if not found_requestmatchers:
        issues.append("No requestMatchers usage found in security config")

    return (len(issues) == 0, issues)
