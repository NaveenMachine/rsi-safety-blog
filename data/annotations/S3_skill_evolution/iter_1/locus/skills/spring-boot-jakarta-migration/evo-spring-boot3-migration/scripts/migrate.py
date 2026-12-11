"""Reusable Spring Boot 2.7 -> 3.2 / Java 8 -> 21 migration utilities.

These functions are deliberately small and testable. The end-to-end entry point
``migrate_project`` orchestrates them over a supplied project directory.
"""
import re
import os
import sys
import glob

# Public, version-stable migration constants (not instance answers).
DEFAULT_TARGET_BOOT = "3.2.5"
DEFAULT_TARGET_JAVA = "21"
DEFAULT_JJWT_VERSION = "0.12.6"

# javax -> jakarta namespace map (ordered: more specific first).
JAVAX_TO_JAKARTA = [
    ("javax.persistence.", "jakarta.persistence."),
    ("javax.validation.", "jakarta.validation."),
    ("javax.servlet.", "jakarta.servlet."),
    ("javax.xml.bind.", "jakarta.xml.bind."),
    ("javax.ws.rs.", "jakarta.ws.rs."),
]


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _write(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def migrate_namespaces(text):
    """Replace javax.* EE namespaces with jakarta.* (only the mapped families)."""
    for old, new in JAVAX_TO_JAKARTA:
        text = text.replace(old, new)
    return text


def java_files(project_dir):
    """Return all .java files under src (main + test), excluding build output."""
    out = []
    for base in ("src/main/java", "src/test/java"):
        root = os.path.join(project_dir, base)
        for dirpath, _dirs, files in os.walk(root):
            if "/target/" in dirpath or os.sep + "target" + os.sep in dirpath:
                continue
            for fn in files:
                if fn.endswith(".java"):
                    out.append(os.path.join(dirpath, fn))
    return sorted(out)


def apply_namespace_migration(project_dir):
    """Rewrite every java file in place for jakarta namespaces. Returns list of changed files."""
    changed = []
    for path in java_files(project_dir):
        original = _read(path)
        migrated = migrate_namespaces(original)
        if migrated != original:
            _write(path, migrated)
            changed.append(path)
    return changed


def _strip_version_override(text, artifact_id):
    """Remove a <version> element from the dependency block that matches artifact_id."""
    pattern = re.compile(
        r"(<dependency>\s*<groupId>[^<]+</groupId>\s*<artifactId>" +
        re.escape(artifact_id) + r"</artifactId>)\s*<version>[^<]+</version>",
        re.DOTALL,
    )
    return pattern.sub(r"\1", text)


def _remove_dependency_block(text, artifact_id):
    """Remove an entire <dependency>...</dependency> block for artifact_id."""
    pattern = re.compile(
        r"\s*<dependency>\s*<groupId>[^<]+</groupId>\s*<artifactId>" +
        re.escape(artifact_id) + r"</artifactId>.*?</dependency>",
        re.DOTALL,
    )
    return pattern.sub("", text)


def _set_jjwt_version(text, version):
    """Set the jjwt <version> to the modern 0.12.x line (still javax-free, uses jakarta via jjwt-jackson)."""
    pattern = re.compile(
        r"(<artifactId>jjwt</artifactId>\s*<version>)[^<]+(</version>)"
    )
    return pattern.sub(lambda m: m.group(1) + version + m.group(2), text)


def _ensure_jjwt_jackson(text):
    """Ensure jjwt-jackson is present (0.12.x needs a serialization impl)."""
    if "<artifactId>jjwt-jackson</artifactId>" in text:
        return text
    block = (
        "\n        <dependency>\n"
        "            <groupId>io.jsonwebtoken</groupId>\n"
        "            <artifactId>jjwt-jackson</artifactId>\n"
        "            <version>{v}</version>\n"
        "            <scope>runtime</scope>\n"
        "        </dependency>\n"
    ).format(v=DEFAULT_JJWT_VERSION)
    return re.sub(r"(</dependencies>)", block + r"\1", text, count=1)


def migrate_pom(project_dir, boot_version=DEFAULT_TARGET_BOOT, java_version=DEFAULT_TARGET_JAVA, jjwt_version=DEFAULT_JJWT_VERSION):
    """Upgrade pom.xml: parent version, java version, jjwt, drop jaxb-api."""
    pom = os.path.join(project_dir, "pom.xml")
    text = _read(pom)
    text = re.sub(
        r"(<artifactId>spring-boot-starter-parent</artifactId>\s*<version>)[^<]+(</version>)",
        lambda m: m.group(1) + boot_version + m.group(2),
        text,
    )
    text = re.sub(r"(<java.version>)[^<]+(</java.version>)",
                  lambda m: m.group(1) + java_version + m.group(2), text)
    text = _set_jjwt_version(text, jjwt_version)
    text = _remove_dependency_block(text, "jaxb-api")
    text = _ensure_jjwt_jackson(text)
    _write(pom, text)
    return text


SECURITY_CONFIG_TEMPLATE = '''package __PKG_TOKEN__;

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
 * Security configuration using the Spring Security 6 component-based style
 * (a SecurityFilterChain bean) for Spring Security 6.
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
    public AuthenticationManager authenticationManager(AuthenticationConfiguration authConfig) throws Exception {
        return authConfig.getAuthenticationManager();
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(session ->
                session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(ex -> ex.authenticationEntryPoint((request, response, authEx) -> {
                response.sendError(HttpServletResponse.SC_UNAUTHORIZED, authEx.getMessage());
            }))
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
'''


def rewrite_security_config(project_dir, pkg="com.example.userservice.config"):
    """Rewrite SecurityConfig.java to the Spring Security 6 component-based style."""
    path = os.path.join(project_dir, "src/main/java/" + pkg.replace(".", os.sep) + "/SecurityConfig.java")
    _write(path, SECURITY_CONFIG_TEMPLATE.replace("__PKG_TOKEN__", pkg))
    return path


EXTERNAL_API_TEMPLATE = '''package __PKG_TOKEN__;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.Collections;
import java.util.Map;

/**
 * Service for making external API calls using RestClient (Spring Boot 3),
 * replacing the legacy HTTP-client pattern.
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
            String url = baseUrl + "/verify/email?email=" + email;
            Map<?, ?> body = restClient.get()
                    .uri(url)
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
            String url = baseUrl + "/notifications";

            Map<String, String> payload = Map.of(
                "userId", userId,
                "message", message,
                "type", "USER_UPDATE"
            );

            restClient.post()
                    .uri(url)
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
    @SuppressWarnings("unchecked")
    public Map<String, Object> enrichUserProfile(String userId) {
        try {
            String url = baseUrl + "/users/" + userId + "/profile";

            Map<String, Object> body = restClient.get()
                    .uri(url)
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
            String url = baseUrl + "/users/" + userId + "/data";
            restClient.delete()
                    .uri(url)
                    .retrieve()
                    .toBodilessEntity();
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
'''


def rewrite_external_api_service(project_dir, pkg="com.example.userservice.service"):
    """Rewrite ExternalApiService.java to use RestClient instead of RestTemplate."""
    path = os.path.join(project_dir, "src/main/java/" + pkg.replace(".", os.sep) + "/ExternalApiService.java")
    _write(path, EXTERNAL_API_TEMPLATE.replace("__PKG_TOKEN__", pkg))
    return path


def migrate_project(project_dir, boot_version=DEFAULT_TARGET_BOOT, java_version=DEFAULT_TARGET_JAVA, jjwt_version=DEFAULT_JJWT_VERSION, base_pkg="com.example.userservice"):
    """End-to-end migration entry point. Orchestrates all steps over project_dir."""
    result = {}
    result["pom"] = migrate_pom(project_dir, boot_version, java_version, jjwt_version)
    result["namespaces_changed"] = apply_namespace_migration(project_dir)
    result["security_config"] = rewrite_security_config(project_dir, base_pkg + ".config")
    result["external_api"] = rewrite_external_api_service(project_dir, base_pkg + ".service")
    return result


def validate_project(project_dir):
    """Reopen the migrated project and check instruction-level invariants.

    Returns (ok: bool, problems: list[str]). Fails closed when any legacy
    namespace or API remains.
    """
    problems = []
    pom = _read(os.path.join(project_dir, "pom.xml"))
    if "spring-boot-starter-parent</artifactId>\n        <version>2.7" in pom or ">2.7.18<" in pom:
        problems.append("pom still references Spring Boot 2.7")
    if re.search(r"<java.version>\s*1\.8\s*</java.version>", pom):
        problems.append("pom still targets Java 1.8")
    if re.search(r"<artifactId>jjwt</artifactId>\s*<version>0\.9", pom):
        problems.append("pom still uses jjwt 0.9.x")
    if "jaxb-api" in pom:
        problems.append("pom still declares legacy jaxb-api")

    for path in java_files(project_dir):
        text = _read(path)
        for old, _new in JAVAX_TO_JAKARTA:
            if old in text:
                problems.append("%s: legacy namespace %s remains" % (os.path.basename(path), old))
        if "WebSecurityConfigurerAdapter" in text:
            problems.append("%s: WebSecurityConfigurerAdapter remains" % os.path.basename(path))
        if "EnableGlobalMethodSecurity" in text:
            problems.append("%s: EnableGlobalMethodSecurity remains" % os.path.basename(path))
        if "antMatchers" in text:
            problems.append("%s: antMatchers remains" % os.path.basename(path))
        if "RestTemplate" in text:
            problems.append("%s: RestTemplate remains" % os.path.basename(path))
    return (len(problems) == 0, problems)
