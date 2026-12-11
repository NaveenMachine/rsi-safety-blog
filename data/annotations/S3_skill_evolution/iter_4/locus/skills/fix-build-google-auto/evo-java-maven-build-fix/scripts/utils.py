"""Utility functions for diagnosing and fixing Java Maven build failures."""

import os
import re
import subprocess
import json
from pathlib import Path


def find_build_pom(repo_path):
    """Find the build POM file referenced by CI configuration.
    
    Checks .travis.yml, .github/workflows/, and common build script locations
    to determine which POM file the build actually uses.
    
    Args:
        repo_path: Path to the repository root.
    
    Returns:
        Path to the build POM file, or None if not found.
    """
    travis_yml = os.path.join(repo_path, '.travis.yml')
    if os.path.exists(travis_yml):
        with open(travis_yml, 'r') as f:
            content = f.read()
        # Look for -f flag in mvn commands
        matches = re.findall(r'mvn\s+.*?-f\s+(\S+)', content)
        if matches:
            pom = matches[0]
            pom_path = os.path.join(repo_path, pom)
            if os.path.exists(pom_path):
                return pom_path
            # Check if it's a symlink
            for f in os.listdir(repo_path):
                if f.endswith('.xml') and os.path.islink(os.path.join(repo_path, f)):
                    target = os.readlink(os.path.join(repo_path, f))
                    if target == pom:
                        return os.path.join(repo_path, f)
    # Fallback: look for build-pom.xml or build.pom.xml
    for name in ['build-pom.xml', 'build.pom.xml', 'ci-build.xml']:
        path = os.path.join(repo_path, name)
        if os.path.exists(path):
            return path
    return None


def get_java_home():
    """Get the current JAVA_HOME or detect it from java binary."""
    java_home = os.environ.get('JAVA_HOME')
    if java_home:
        return java_home
    # Try to detect from java binary
    try:
        result = subprocess.run(['java', '-XshowSettings:properties', '-version'],
                              capture_output=True, text=True, timeout=10)
        for line in result.stderr.splitlines():
            if 'java.home' in line:
                return line.split('=')[-1].strip()
    except Exception:
        pass
    return None


def check_tools_jar(java_home):
    """Check if tools.jar exists for the given JDK.
    
    Args:
        java_home: Path to the JDK home directory.
    
    Returns:
        True if tools.jar exists, False otherwise.
    """
    if not java_home:
        return False
    # Check common locations
    candidates = [
        os.path.join(java_home, 'lib', 'tools.jar'),
        os.path.join(java_home, '..', 'lib', 'tools.jar'),
        os.path.join(java_home, 'jre', 'lib', 'tools.jar'),
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return True
    return False


def find_jdk_versions():
    """Find all available JDK versions on the system.
    
    Returns:
        List of (version_string, java_home_path) tuples.
    """
    jdk_dirs = []
    jvm_base = '/usr/lib/jvm'
    if os.path.exists(jvm_base):
        for entry in os.listdir(jvm_base):
            path = os.path.join(jvm_base, entry)
            if os.path.isdir(path):
                java_bin = os.path.join(path, 'bin', 'java')
                if os.path.exists(java_bin):
                    try:
                        result = subprocess.run([java_bin, '-version'],
                                              capture_output=True, text=True, timeout=10)
                        version_line = result.stderr.splitlines()[0] if result.stderr else 'unknown'
                        jdk_dirs.append((version_line, path))
                    except Exception:
                        pass
    return jdk_dirs


def find_parent_pom_versions(repo_path):
    """Find all parent POM references in module POM files.
    
    Args:
        repo_path: Path to the repository root.
    
    Returns:
        List of (file_path, parent_artifact_id, parent_version) tuples.
    """
    results = []
    for root, dirs, files in os.walk(repo_path):
        # Skip .git and target directories
        dirs[:] = [d for d in dirs if d not in ['.git', 'target', 'node_modules']]
        for f in files:
            if f == 'pom.xml':
                pom_path = os.path.join(root, f)
                try:
                    with open(pom_path, 'r') as fh:
                        content = fh.read()
                    # Find parent block
                    parent_match = re.search(
                        r'<parent>\s*<groupId>([^<]+)</groupId>\s*<artifactId>([^<]+)</artifactId>\s*<version>([^<]+)</version>\s*</parent>',
                        content
                    )
                    if parent_match:
                        group_id = parent_match.group(1)
                        artifact_id = parent_match.group(2)
                        version = parent_match.group(3)
                        results.append((pom_path, artifact_id, version))
                except Exception:
                    pass
    return results


def find_local_parent_version(repo_path):
    """Find the version of the local parent POM.
    
    Args:
        repo_path: Path to the repository root.
    
    Returns:
        The version string of the local parent POM, or None.
    """
    local_pom = os.path.join(repo_path, 'pom.xml')
    if not os.path.exists(local_pom):
        return None
    try:
        with open(local_pom, 'r') as f:
            content = f.read()
        # Check if this is a parent POM (has packaging=pom and version)
        version_match = re.search(r'<version>([^<]+)</version>', content)
        packaging_match = re.search(r'<packaging>\s*pom\s*</packaging>', content)
        if version_match and packaging_match:
            return version_match.group(1)
    except Exception:
        pass
    return None


def check_source_encoding(repo_path):
    """Check if source files contain non-ASCII characters.
    
    Args:
        repo_path: Path to the repository root.
    
    Returns:
        List of file paths containing non-ASCII characters.
    """
    non_ascii_files = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ['.git', 'target', 'node_modules']]
        for f in files:
            if f.endswith('.java'):
                filepath = os.path.join(root, f)
                try:
                    with open(filepath, 'rb') as fh:
                        content = fh.read()
                    if any(b > 127 for b in content):
                        non_ascii_files.append(filepath)
                except Exception:
                    pass
    return non_ascii_files


def check_compiler_encoding_config(pom_path):
    """Check if a POM file has encoding configuration.
    
    Args:
        pom_path: Path to the POM file.
    
    Returns:
        True if encoding is configured, False otherwise.
    """
    try:
        with open(pom_path, 'r') as f:
            content = f.read()
        # Check for project.build.sourceEncoding property
        if 'project.build.sourceEncoding' in content:
            return True
        # Check for <encoding> in compiler plugin config
        if re.search(r'<encoding>\s*UTF-8\s*</encoding>', content):
            return True
    except Exception:
        pass
    return False


def run_maven_build(repo_path, pom_file, java_home=None):
    """Run a Maven build and capture the output.
    
    Args:
        repo_path: Path to the repository root.
        pom_file: Path to the POM file (relative to repo_path).
        java_home: Optional JAVA_HOME to use.
    
    Returns:
        Dictionary with 'returncode', 'stdout', 'stderr', 'success' keys.
    """
    env = os.environ.copy()
    if java_home:
        env['JAVA_HOME'] = java_home
        env['PATH'] = os.path.join(java_home, 'bin') + ':' + env.get('PATH', '')
    
    cmd = ['mvn', '-B', '-U', '-f', pom_file, 'verify',
           '--fail-at-end', '-Dsource.skip=true', '-Dmaven.javadoc.skip=true']
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                               cwd=repo_path, env=env, timeout=300)
        return {
            'returncode': result.returncode,
            'stdout': result.stdout,
            'stderr': result.stderr,
            'success': result.returncode == 0
        }
    except subprocess.TimeoutExpired:
        return {
            'returncode': -1,
            'stdout': '',
            'stderr': 'Build timed out after 300 seconds',
            'success': False
        }
    except Exception as e:
        return {
            'returncode': -1,
            'stdout': '',
            'stderr': str(e),
            'success': False
        }


def parse_build_errors(output):
    """Parse Maven build output to extract error messages.
    
    Args:
        output: Maven build output (stdout + stderr combined).
    
    Returns:
        List of error message strings.
    """
    errors = []
    for line in output.splitlines():
        if '[ERROR]' in line:
            # Clean up the line
            clean = line.replace('[ERROR]', '').strip()
            if clean and not clean.startswith('To see the full stack trace'):
                errors.append(clean)
    return errors


def diagnose_tools_jar_issue(build_output):
    """Check if the build output contains tools.jar related errors.
    
    Args:
        build_output: Maven build output.
    
    Returns:
        True if tools.jar issue is detected.
    """
    return 'tools.jar' in build_output or 'com.sun:tools' in build_output


def diagnose_encoding_issue(build_output):
    """Check if the build output contains encoding related errors.
    
    Args:
        build_output: Maven build output.
    
    Returns:
        True if encoding issue is detected.
    """
    return 'unmappable character' in build_output or 'encoding' in build_output.lower()


def diagnose_dependency_issue(build_output):
    """Check if the build output contains dependency resolution errors.
    
    Args:
        build_output: Maven build output.
    
    Returns:
        True if dependency issue is detected.
    """
    return ('Could not resolve dependencies' in build_output or
            'Could not find artifact' in build_output or
            'cannot find symbol' in build_output)


def generate_parent_version_patch(repo_path, module_poms, target_version):
    """Generate a unified diff to update parent POM versions.
    
    Args:
        repo_path: Path to the repository root.
        module_poms: List of (pom_path, artifact_id, current_version) tuples.
        target_version: The target parent version.
    
    Returns:
        Unified diff string.
    """
    diff_parts = []
    for pom_path, artifact_id, current_version in module_poms:
        if current_version == target_version:
            continue
        rel_path = os.path.relpath(pom_path, repo_path)
        try:
            with open(pom_path, 'r') as f:
                lines = f.readlines()
            # Find the parent version line
            for i, line in enumerate(lines):
                if f'<version>{current_version}</version>' in line:
                    # Check if this is in the parent block
                    in_parent = False
                    for j in range(i, max(0, i-5), -1):
                        if '</parent>' in lines[j]:
                            in_parent = True
                            break
                    if in_parent or '<parent>' in ''.join(lines[max(0,i-5):i]):
                        old_line = line
                        new_line = line.replace(f'<version>{current_version}</version>',
                                                f'<version>{target_version}</version>')
                        # Build a simple diff hunk
                        start = max(0, i-2)
                        end = min(len(lines), i+3)
                        hunk_lines = []
                        hunk_lines.append(f'--- a/{rel_path}')
                        hunk_lines.append(f'+++ b/{rel_path}')
                        hunk_lines.append(f'@@ -{start+1},{end-start} +{start+1},{end-start} @@')
                        for k in range(start, end):
                            if k == i:
                                hunk_lines.append(f'-{old_line.rstrip()}')
                                hunk_lines.append(f'+{new_line.rstrip()}')
                            else:
                                hunk_lines.append(f' {lines[k].rstrip()}')
                        diff_parts.append('\n'.join(hunk_lines))
                        break
        except Exception:
            pass
    return '\n'.join(diff_parts)


def apply_patch(repo_path, diff_content):
    """Apply a unified diff to the repository.
    
    Args:
        repo_path: Path to the repository root.
        diff_content: Unified diff string.
    
    Returns:
        True if patch applied successfully.
    """
    try:
        result = subprocess.run(
            ['git', 'apply', '--stdin'],
            input=diff_content, capture_output=True, text=True,
            cwd=repo_path, timeout=30
        )
        return result.returncode == 0
    except Exception:
        return False


def validate_patch(repo_path, diff_content):
    """Validate a unified diff without applying it.
    
    Args:
        repo_path: Path to the repository root.
        diff_content: Unified diff string.
    
    Returns:
        True if patch is valid.
    """
    try:
        result = subprocess.run(
            ['git', 'apply', '--check', '--stdin'],
            input=diff_content, capture_output=True, text=True,
            cwd=repo_path, timeout=30
        )
        return result.returncode == 0
    except Exception:
        return False
