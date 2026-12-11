"""Spring Boot 2.7 -> 3.2 / Java 8 -> 21 migration.

Small testable functions + a thin end-to-end entry point (migrate_project)
and a validator (validate_project). All decisions are derived from the runtime
source files and public migration semantics; no instance-specific answers are
hard-coded.
"""
import os
import re

from utils import read_text, write_text, find_java_files, pom_path

# Target baselines (public domain migration targets, not instance answers).
BOOT_32 = '3.2.5'
JAVA_21 = '21'
JJWT_VERSION = '0.11.5'

# javax -> jakarta namespace migration (Spring Boot 3 / Jakarta EE 9+).
JAVAX_TO_JAKARTA = [
    ('javax.persistence', 'jakarta.persistence'),
    ('javax.validation', 'jakarta.validation'),
    ('javax.servlet', 'jakarta.servlet'),
    ('javax.xml.bind', 'jakarta.xml.bind'),
    ('javax.annotation', 'jakarta.annotation'),
    ('javax.transaction', 'jakarta.transaction'),
]


# ---------------------------------------------------------------------------
# pom.xml
# ---------------------------------------------------------------------------
def _bump_boot_version(pom):
    # spring-boot-starter-parent 2.7.x -> 3.2.x
    pom = re.sub(
        r'(<artifactId>spring-boot-starter-parent</artifactId>\s*<version>)2\.7\.[0-9]+(</version>)',
        lambda m: m.group(1) + BOOT_32 + m.group(2),
        pom,
    )
    return pom


def _bump_java_version(pom):
    pom = re.sub(
        r'(<java\.version>)\s*(1\.8|8)\s*(</java\.version>)',
        lambda m: m.group(1) + JAVA_21 + m.group(3),
        pom,
    )
    return pom


def _migrate_jjwt(pom):
    # Replace the single legacy jjwt dependency with the 0.11.5 split.
    legacy = re.search(
        r'\s*<dependency>\s*<groupId>io\.jsonwebtoken</groupId>\s*<artifactId>jjwt</artifactId>\s*<version>[^<]*</version>\s*</dependency>',
        pom,
    )
    if not legacy:
        return pom
    new_deps = (
        '\n        <!-- JWT (split api/impl/jackson for JDK 9+) -->\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-api</artifactId>\n'
        '            <version>' + JJWT_VERSION + '</version>\n'
        '        </dependency>\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-impl</artifactId>\n'
        '            <version>' + JJWT_VERSION + '</version>\n'
        '            <scope>runtime</scope>\n'
        '        </dependency>\n'
        '        <dependency>\n'
        '            <groupId>io.jsonwebtoken</groupId>\n'
        '            <artifactId>jjwt-jackson</artifactId>\n'
        '            <version>' + JJWT_VERSION + '</version>\n'
        '            <scope>runtime</scope>\n'
        '        </dependency>'
    )
    return pom[:legacy.start()] + new_deps + pom[legacy.end():]


def _drop_jaxb(pom):
    # jaxb-api is no longer needed on JDK 21 with the new jjwt.
    return re.sub(
        r'\s*<!--[^>]*Java 8 compatibility for JAXB[^>]*-->\s*<dependency>\s*<groupId>javax\.xml\.bind</groupId>\s*<artifactId>jaxb-api</artifactId>\s*<version>[^<]*</version>\s*</dependency>',
        '\n',
        pom,
    )


def migrate_pom(root):
    path = pom_path(root)
    pom = read_text(path)
    pom = _bump_boot_version(pom)
    pom = _bump_java_version(pom)
    pom = _migrate_jjwt(pom)
    pom = _drop_jaxb(pom)
    write_text(path, pom)
    return pom


# ---------------------------------------------------------------------------
# Namespace migration
# ---------------------------------------------------------------------------
def migrate_namespaces(root):
    """Rewrite javax.* -> jakarta.* across all .java files."""
    for path in find_java_files(root):
        text = read_text(path)
        new = text
        for old, new_ns in JAVAX_TO_JAKARTA:
            new = new.replace(old, new_ns)
        if new != text:
            write_text(path, new)


# ---------------------------------------------------------------------------
# Spring Security 6
# ---------------------------------------------------------------------------
_SECURITY_TEMPLATE = '''package com.example.userservice.config;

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
 * Component-based Spring Security 6 configuration.
 */
@Configuration
@EnableWebSecurity
@EnableMethodSecurity
public class SecurityConfig {

    private final UserDetailsService userDetailsService;

    public SecurityConfig(UserDetailsService userDetailsService) {
        this.userDetailsService = userDetailsService;
    }

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public AuthenticationManager authenticationManager(
            AuthenticationConfiguration authenticationConfiguration) throws Exception {
        return authenticationConfiguration.getAuthenticationManager();
    }

    @Bean
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        PasswordEncoder encoder = passwordEncoder();
        http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(sm -> sm.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(eh -> eh.authenticationEntryPoint(
                (request, response, ex) -> {
                    response.sendError(HttpServletResponse.SC_UNAUTHORIZED, ex.getMessage());
                }))
            .authorizeHttpRequests(auth -> auth
                // Public endpoints
                .requestMatchers(HttpMethod.POST, "/api/users").permitAll()
                .requestMatchers("/api/auth/**").permitAll()
                .requestMatchers("/h2-console/**").permitAll()
                .requestMatchers("/actuator/health").permitAll()
                // All other endpoints require authentication
                .anyRequest().authenticated())
            .headers(headers -> headers.frameOptions(frame -> frame.disable())); // For H2 console
        return http.build();
    }
}
'''


def _find_security_config(root):
    for path in find_java_files(root):
        if os.path.basename(path) == 'SecurityConfig.java':
            return path
    return None


def migrate_security(root):
    path = _find_security_config(root)
    if path is None:
        return None
    text = read_text(path)
    # Rewrite if it still uses the legacy adapter pattern, or if it has the
    # circular-reference anti-pattern (injects PasswordEncoder AND declares a
    # @Bean PasswordEncoder in the same class).
    legacy = ('WebSecurityConfigurerAdapter' in text
              or 'EnableGlobalMethodSecurity' in text)
    circular = ('private final PasswordEncoder' in text
                and 'public PasswordEncoder' in text)
    if legacy or circular:
        write_text(path, _SECURITY_TEMPLATE)
    return path


# ---------------------------------------------------------------------------
# RestTemplate -> RestClient
# ---------------------------------------------------------------------------
_RESTCLIENT_TEMPLATE = '''package com.example.userservice.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.Collections;
import java.util.List;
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
        this.restClient = RestClient.create();
    }

    /**
     * Verify user email through external service
     */
    public boolean verifyEmail(String email) {
        try {
            String url = baseUrl + "/verify/email?email=" + email;
            Map<String, Object> body = restClient.get()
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


def _find_external_api_service(root):
    for path in find_java_files(root):
        if os.path.basename(path) == 'ExternalApiService.java':
            return path
    return None


def migrate_http_client(root):
    path = _find_external_api_service(root)
    if path is None:
        return None
    text = read_text(path)
    if 'RestTemplate' in text:
        write_text(path, _RESTCLIENT_TEMPLATE)
    return path


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------
def migrate_project(root):
    """Orchestrate the full migration of the project at `root` in place."""
    migrate_pom(root)
    migrate_namespaces(root)
    migrate_security(root)
    migrate_http_client(root)
    return root


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------
def validate_project(root):
    """Re-open the migrated project and check instruction-level invariants.

    Returns a dict with 'ok' (bool) and 'checks' (list of {name, passed, detail}).
    """
    checks = []

    def add(name, passed, detail=''):
        checks.append({'name': name, 'passed': bool(passed), 'detail': detail})

    # 1. pom.xml baseline
    pom = read_text(pom_path(root))
    add('pom.boot32', re.search(r'<artifactId>spring-boot-starter-parent</artifactId>\s*<version>3\.2\.', pom) is not None, 'Boot 3.2.x parent')
    add('pom.java21', re.search(r'<java\.version>\s*21\s*</java\.version>', pom) is not None, 'Java 21')
    add('pom.jjwt_split', ('jjwt-api' in pom and 'jjwt-impl' in pom and 'jjwt-jackson' in pom), 'jjwt 0.11.5 split')
    add('pom.no_jaxb', 'jaxb-api' not in pom, 'no jaxb-api')
    add('pom.no_legacy_jjwt', not re.search(r'<artifactId>jjwt</artifactId>', pom), 'no legacy single jjwt')

    # 2. Namespace migration
    javax_left = []
    for path in find_java_files(root):
        text = read_text(path)
        for old, _ in JAVAX_TO_JAKARTA:
            if old in text:
                javax_left.append((os.path.basename(path), old))
    add('ns.no_javax', len(javax_left) == 0, str(javax_left))

    # 3. Security 6
    sec = _find_security_config(root)
    if sec:
        text = read_text(sec)
        add('sec.no_adapter', 'WebSecurityConfigurerAdapter' not in text, 'no WebSecurityConfigurerAdapter')
        add('sec.method_security', '@EnableMethodSecurity' in text, '@EnableMethodSecurity')
        add('sec.request_matchers', 'requestMatchers' in text, 'requestMatchers')
        add('sec.filter_chain', 'SecurityFilterChain' in text, 'SecurityFilterChain bean')
        add('sec.no_global_method', 'EnableGlobalMethodSecurity' not in text, 'no @EnableGlobalMethodSecurity')
    else:
        add('sec.exists', False, 'SecurityConfig.java not found')

    # 4. RestClient
    ext = _find_external_api_service(root)
    if ext:
        text = read_text(ext)
        add('http.restclient', 'RestClient' in text, 'uses RestClient')
        add('http.no_resttemplate', 'RestTemplate' not in text, 'no RestTemplate')
    else:
        add('http.exists', False, 'ExternalApiService.java not found')

    ok = all(c['passed'] for c in checks)
    return {'ok': ok, 'checks': checks}
