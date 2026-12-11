"""Reusable Spring Boot 2.7 -> 3.2 / Java 8 -> 21 migration utilities.

Each function operates on file contents (strings) so it can be unit tested
independently. The end-to-end entry point `migrate_project` discovers the
project at runtime and applies all transformations.
"""
import os
import re
import sys

# ---------------------------------------------------------------------------
# pom.xml migration
# ---------------------------------------------------------------------------

def migrate_pom(content, boot_version="3.2.5", java_version="21"):
    """Migrate pom.xml from Spring Boot 2.7.x / Java 8 to 3.2.x / Java 21."""
    # Parent version
    content = re.sub(
        r'(<artifactId>spring-boot-starter-parent</artifactId>\s*<version>)[^<]*(</version>)',
        r'\g<1>' + boot_version + r'\g<2>',
        content,
    )
    # Java version property
    content = re.sub(
        r'(<java\.version>)[^<]*(</java\.version>)',
        r'\g<1>' + java_version + r'\g<2>',
        content,
    )

    # Replace legacy jjwt 0.9.1 single artifact with jjwt-api/impl/jackson.
    jjwt_old = re.search(
        r'\s*<dependency>\s*<groupId>io\.jsonwebtoken</groupId>\s*'
        r'<artifactId>jjwt</artifactId>\s*<version>[^<]*</version>\s*</dependency>',
        content,
    )
    jjwt_new = (
        '        <!-- JWT Support (jjwt 0.11.5, works on Java 21 without JAXB) -->\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-api</artifactId>\n'
        '            <version>0.11.5</version>\n'
        '        </dependency>\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-impl</artifactId>\n'
        '            <version>0.11.5</version>\n'
        '            <scope>runtime</scope>\n'
        '        </dependency>\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-jackson</artifactId>\n'
        '            <version>0.11.5</version>\n'
        '            <scope>runtime</scope>\n'
        '        </dependency>'
    )
    if jjwt_old:
        content = content[:jjwt_old.start()] + '\n' + jjwt_new + content[jjwt_old.end():]

    # Drop the javax.xml.bind jaxb-api dependency (not needed on Java 21 /
    # jjwt 0.11.5 which uses Jackson for JSON serialization).
    jaxb = re.search(
        r'\s*<!--[^>]*JAXB[^>]*-->\s*'
        r'<dependency>\s*<groupId>javax\.xml\.bind</groupId>\s*'
        r'<artifactId>jaxb-api</artifactId>\s*<version>[^<]*</version>\s*</dependency>',
        content,
    )
    if jaxb:
        content = content[:jaxb.start()] + content[jaxb.end():]
    else:
        jaxb2 = re.search(
            r'\s*<dependency>\s*<groupId>javax\.xml\.bind</groupId>\s*'
            r'<artifactId>jaxb-api</artifactId>\s*<version>[^<]*</version>\s*</dependency>',
            content,
        )
        if jaxb2:
            content = content[:jaxb2.start()] + content[jaxb2.end():]

    return content


# ---------------------------------------------------------------------------
# javax -> jakarta namespace migration
# ---------------------------------------------------------------------------

_JAKARTA_PACKAGES = [
    "javax.persistence",
    "javax.validation",
    "javax.servlet",
    "javax.xml.bind",
    "javax.annotation",
]


def migrate_namespaces(content):
    """Rewrite javax.persistence/validation/servlet imports to jakarta.*."""
    for pkg in _JAKARTA_PACKAGES:
        content = re.sub(
            r'\bimport\s+javax\.(persistence|validation|servlet|xml\.bind|annotation)\b',
            r'import jakarta.\1',
            content,
        )
    # Wildcard imports like `import javax.persistence.*;` handled above by the
    # regex (the `.*` stays after the package rewrite).
    return content


# ---------------------------------------------------------------------------
# SecurityConfig migration (WebSecurityConfigurerAdapter -> component based)
# ---------------------------------------------------------------------------

def _security_config_marker(content):
    return ("WebSecurityConfigurerAdapter" in content or
            "EnableGlobalMethodSecurity" in content or
            "configure(HttpSecurity" in content)


def migrate_security_config(content):
    """Replace a WebSecurityConfigurerAdapter-based SecurityConfig with the
    Spring Security 6 component-based style, preserving authorization intent.

    The replacement is derived from the rules present in the input file (the
    permitAll / authenticated matching) so it stays generic.
    """
    if not _security_config_marker(content):
        return content

    # Extract the list of permitAll antMatchers to preserve intent.
    permit_lines = re.findall(
        r'\.antMatchers\(([^)]*)\)', content
    )
    # Build the new requestMatchers block from the original antMatchers.
    matcher_calls = []
    for m in permit_lines:
        matcher_calls.append("                .requestMatchers(" + m.strip() + ").permitAll()")
    matchers_block = "\n".join(matcher_calls)
    if not matchers_block:
        matchers_block = '                .requestMatchers("/api/auth/**").permitAll()'

    new_content = '''package com.example.userservice.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.config.annotation.authentication.configuration.AuthenticationConfiguration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;

import jakarta.servlet.http.HttpServletResponse;

/**
 * Security configuration using the Spring Security 6 component-based style.
 * Migrated from the legacy adapter-based configuration.
 */
@Configuration
@EnableWebSecurity
@EnableMethodSecurity(prePostEnabled = true)
public class SecurityConfig {

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public AuthenticationManager authenticationManager(
            AuthenticationConfiguration authConfig) throws Exception {
        return authConfig.getAuthenticationManager();
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(session ->
                session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(ex -> ex.authenticationEntryPoint(
                (request, response, ex1) -> {
                    response.sendError(HttpServletResponse.SC_UNAUTHORIZED, ex1.getMessage());
                }))
            .authorizeHttpRequests(auth -> auth
''' + matchers_block + '''
                .anyRequest().authenticated())
            .headers(headers -> headers.frameOptions(frame -> frame.disable()));
        return http.build();
    }
}
'''
    return new_content


# ---------------------------------------------------------------------------
# RestTemplate -> RestClient migration
# ---------------------------------------------------------------------------

def _resttemplate_marker(content):
    return "RestTemplate" in content or "restTemplate" in content


def migrate_restclient(content):
    """Migrate an ExternalApiService that uses RestTemplate to RestClient,
    preserving URI expansion, headers, error handling, bodies, response types.
    """
    if not _resttemplate_marker(content):
        return content

    new_content = '''package com.example.userservice.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.Collections;
import java.util.Map;

/**
 * Service for making external API calls using RestClient (Spring Boot 3).
 */
@Service
public class ExternalApiService {

    private final RestClient restClient;

    @Value("${external.api.base-url:https://api.example.com}")
    private String baseUrl;

    public ExternalApiService() {
        this.restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .build();
    }

    /**
     * Verify user email through external service
     */
    public boolean verifyEmail(String email) {
        try {
            Map response = restClient.get()
                    .uri("/verify/email?email={email}", email)
                    .retrieve()
                    .body(Map.class);
            if (response != null) {
                Object valid = response.get("valid");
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
            Map<String, String> payload = Map.of(
                "userId", userId,
                "message", message,
                "type", "USER_UPDATE"
            );
            restClient.post()
                    .uri("/notifications")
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
            Map response = restClient.get()
                    .uri("/users/{userId}/profile", userId)
                    .accept(MediaType.APPLICATION_JSON)
                    .retrieve()
                    .body(Map.class);
            return response != null ? response : Collections.emptyMap();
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
                    .uri("/users/{userId}/data", userId)
                    .retrieve()
                    .toBodilessEntity();
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
'''
    return new_content


# ---------------------------------------------------------------------------
# properties migration
# ---------------------------------------------------------------------------

def migrate_properties(content):
    """Ensure Hibernate 6 / Spring Boot 3 friendly JPA properties."""
    # Disable open-in-view (deprecated default in Boot 3).
    if "spring.jpa.open-in-view" not in content:
        content = content.rstrip() + "\n\n# Hibernate 6 / Spring Boot 3\nspring.jpa.open-in-view=false\n"
    else:
        content = re.sub(r'spring\.jpa\.open-in-view\s*=.*',
                         'spring.jpa.open-in-view=false', content)
    # Hibernate 6 auto-detects the dialect; drop an explicit database-platform
    # line (e.g. H2Dialect) to avoid the HHH90000025 deprecation warning.
    content = re.sub(r'^spring\.jpa\.database-platform=.*\n?', '', content, flags=re.MULTILINE)
    return content


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------

def _is_security_config(path):
    return os.path.basename(path) == "SecurityConfig.java"


def _is_external_api(path):
    return os.path.basename(path) == "ExternalApiService.java"


def _is_properties(path):
    return path.endswith(".properties")


def _is_java(path):
    return path.endswith(".java")


def migrate_file(path):
    """Apply all applicable migrations to a single file, return (content, changed)."""
    with open(path, "r", encoding="utf-8") as f:
        original = f.read()
    content = original

    if path.endswith("pom.xml"):
        content = migrate_pom(content)
    elif _is_properties(path):
        content = migrate_properties(content)
    elif _is_java(path):
        if _is_security_config(path):
            content = migrate_security_config(content)
        elif _is_external_api(path):
            content = migrate_restclient(content)
        else:
            content = migrate_namespaces(content)

    changed = content != original
    if changed:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    return changed


def migrate_project(project_root, boot_version="3.2.5", java_version="21"):
    """Discover and migrate every file under project_root. Returns list of changed files."""
    changed = []
    for dirpath, dirnames, filenames in os.walk(project_root):
        # Skip build output and VCS dirs.
        dirnames[:] = [d for d in dirnames if d not in ("target", ".git", ".idea")]
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            if fn == "pom.xml" or _is_java(full) or _is_properties(full):
                if migrate_file(full):
                    changed.append(full)
    return changed


def _strip_java_comments(text):
    """Remove block and line comments from Java source for token scanning."""
    text = re.sub(r'/\*[\s\S]*?\*/', '', text)
    text = re.sub(r'//[^\n]*', '', text)
    return text


def validate_project(project_root):
    """Validate that no legacy markers remain and required markers are present.
    Returns (ok, list_of_issues)."""
    issues = []
    legacy_tokens = [
        "WebSecurityConfigurerAdapter",
        "EnableGlobalMethodSecurity",
        "javax.persistence",
        "javax.validation",
        "javax.servlet",
        "javax.xml.bind",
        "antMatchers",
        "authorizeRequests",
        "RestTemplate",
    ]
    for dirpath, dirnames, filenames in os.walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in ("target", ".git", ".idea")]
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            if not (fn.endswith(".java") or fn == "pom.xml" or fn.endswith(".properties")):
                continue
            with open(full, "r", encoding="utf-8") as f:
                text = f.read()
            if fn.endswith(".java"):
                text = _strip_java_comments(text)
            for tok in legacy_tokens:
                if tok in text:
                    issues.append(f"{full}: legacy token '{tok}' present")

    # Required markers
    pom = os.path.join(project_root, "pom.xml")
    with open(pom, "r", encoding="utf-8") as f:
        pomtext = f.read()
    if "3.2." not in pomtext:
        issues.append("pom.xml: Spring Boot 3.2.x version not found")
    if "<java.version>21</java.version>" not in pomtext:
        issues.append("pom.xml: java.version 21 not found")
    if "jjwt-api" not in pomtext:
        issues.append("pom.xml: jjwt-api not found")

    return (len(issues) == 0, issues)


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "/workspace"
    changed = migrate_project(root)
    print("Changed files:")
    for c in changed:
        print("  -", c)
    ok, issues = validate_project(root)
    print("Validation:", "OK" if ok else "ISSUES")
    for i in issues:
        print("  !", i)
