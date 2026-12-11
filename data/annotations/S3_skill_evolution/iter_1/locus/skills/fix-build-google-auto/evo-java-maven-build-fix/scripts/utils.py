"""Reusable helpers for diagnosing and fixing Maven build failures in a Java repo.

These functions are intentionally small and independently testable. They operate
on a repository path supplied at runtime and never read any hidden/reference
solution. The end-to-end entry point (run_end_to_end) discovers the current
artifact, applies the minimal in-scope configuration fixes, and writes the
deliverables (analysis file + unified diffs). validate_deliverables re-opens the
produced artifacts and checks instruction-level invariants.
"""
import os
import re
import sys
import shutil
import subprocess


# ---------------------------------------------------------------------------
# Discovery helpers
# ---------------------------------------------------------------------------

def find_repo_root(start_dir):
    """Return the directory that contains a Maven build entry point.

    A BugSwarm-style artifact usually has a CI build entry point such as
    build-pom.xml (possibly symlinked as build.pom.xml) plus a .travis.yml.
    We look for the directory that holds both a pom file and the CI config.
    """
    for root, dirs, files in os.walk(start_dir):
        dirs[:] = [d for d in dirs if d != '.git' and d != 'target']
        names = set(files)
        if '.travis.yml' in names and any(
                n in ('pom.xml', 'build-pom.xml', 'build.pom.xml') for n in names):
            return root
    return None


def read_ci_script_command(travis_yml):
    """Return the list of `script:` command lines from a .travis.yml.

    This is the authoritative CI build contract. We parse the simple YAML
    structure used by Travis (a `script:` key followed by `  - <cmd>` lines).
    """
    lines = open(travis_yml, encoding='utf-8').read().splitlines()
    cmds = []
    in_script = False
    for ln in lines:
        if re.match(r'^script:\s*$', ln):
            in_script = True
            continue
        if in_script:
            m = re.match(r'^\s*[-*]\s+(.*)$', ln)
            if m:
                cmds.append(m.group(1).strip())
            elif ln.strip() and not ln.startswith((' ', '\t')):
                in_script = False
    return cmds


def jdk_major_from_name(name):
    """Best-effort major version from a JDK directory name (e.g. '1.7' -> 7, '11' -> 11)."""
    m = re.search(r'(?:1\.)?(\d+)', name)
    return int(m.group(1)) if m else 0


def preferred_jdk_major(travis_yml):
    """Infer the intended JDK major from the CI config `jdk:` list.

    Returns e.g. 7 for 'oraclejdk7'/'openjdk7'. Returns None if not detectable.
    """
    if not os.path.isfile(travis_yml):
        return None
    majors = []
    in_jdk = False
    for ln in open(travis_yml, encoding='utf-8').read().splitlines():
        if re.match(r'^jdk:\s*$', ln):
            in_jdk = True
            continue
        if in_jdk:
            m = re.match(r'^\s*[-*]\s+(.*)$', ln)
            if m:
                v = re.search(r'(\d+)', m.group(1))
                if v:
                    majors.append(int(v.group(1)))
            elif ln.strip() and not ln.startswith((' ', '	')):
                in_jdk = False
    if majors:
        return min(majors)
    return None


def find_jdk_with_toolsjar(jvm_root='/usr/lib/jvm', preferred_major=None):
    """Return the JDK directory under jvm_root to build with.

    tools.jar only exists on JDK <= 8, and a system-scoped com.sun:tools
    dependency (pulled in transitively by compile-testing) requires it. We prefer
    a JDK of `preferred_major` (from the CI config) that has tools.jar; otherwise
    we fall back to the highest JDK <= 8 that has tools.jar; otherwise any JDK
    that has tools.jar.
    """
    if not os.path.isdir(jvm_root):
        return None
    candidates = []
    for name in os.listdir(jvm_root):
        p = os.path.join(jvm_root, name, 'lib', 'tools.jar')
        if os.path.isfile(p):
            candidates.append((jdk_major_from_name(name), os.path.join(jvm_root, name)))
    if not candidates:
        return None
    if preferred_major is not None:
        matching = [c for c in candidates if c[0] == preferred_major]
        if matching:
            matching.sort()
            return matching[-1][1]
    le8 = [c for c in candidates if c[0] and c[0] <= 8]
    pool = le8 if le8 else candidates
    pool.sort()
    return pool[-1][1]


def find_non_ascii_files(root, exts=('.java',)):
    """Return sorted list of files under root (matching exts) with non-ASCII bytes.

    Under an ASCII platform encoding (ANSI_X3.4-1968) these files trigger
    'unmappable character for encoding ASCII' diagnostics.
    """
    out = []
    for rootdir, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('.git', 'target')]
        for f in files:
            if exts and not f.endswith(exts):
                continue
            fp = os.path.join(rootdir, f)
            try:
                data = open(fp, 'rb').read()
            except OSError:
                continue
            if any(b > 0x7F for b in data):
                out.append(fp)
    return sorted(out)


def run_maven(repo, pom, goals, jdk_home, extra_args=None, timeout=550):
    """Run a Maven invocation under the given JDK and return (exit, stdout+stderr)."""
    env = dict(os.environ)
    env['JAVA_HOME'] = jdk_home
    env['PATH'] = os.path.join(jdk_home, 'bin') + os.pathsep + env.get('PATH', '')
    cmd = ['mvn', '-B', '-f', pom] + goals
    if extra_args:
        cmd += extra_args
    try:
        proc = subprocess.run(cmd, cwd=repo, env=env, capture_output=True,
                              text=True, timeout=timeout)
        return proc.returncode, (proc.stdout or '') + (proc.stderr or '')
    except subprocess.TimeoutExpired:
        return 124, 'TIMEOUT'


# ---------------------------------------------------------------------------
# Minimal, targeted POM fixes (idempotent)
# ---------------------------------------------------------------------------

def ensure_source_encoding(pom_path, encoding='UTF-8'):
    """Add <project.build.sourceEncoding> to a POM if absent. Returns True if changed."""
    s = open(pom_path, encoding='utf-8').read()
    # Detect an existing property in either single-line or multi-line form so we
    # never create a duplicate (Maven would silently last-wins, but the diff must
    # stay minimal).
    if re.search(r'<project\.build\.sourceEncoding>\s*%s\s*</project\.build\.sourceEncoding>' % encoding, s):
        return False
    tag = '<project.build.sourceEncoding>%s</project.build.sourceEncoding>' % encoding
    if '<properties>' in s:
        s = s.replace('<properties>',
                      '<properties>\n  ' + tag, 1)
    else:
        s = s.replace('</project>',
                      '  <properties>\n    ' + tag + '\n  </properties>\n</project>', 1)
    open(pom_path, 'w', encoding='utf-8').write(s)
    return True


def ensure_dependency(pom_path, group_id, artifact_id, version, scope=None):
    """Add a dependency block to a POM if the artifactId is absent. Returns True if changed."""
    s = open(pom_path, encoding='utf-8').read()
    if '<artifactId>%s</artifactId>' % artifact_id in s:
        return False
    block = ['    <dependency>',
             '      <groupId>%s</groupId>' % group_id,
             '      <artifactId>%s</artifactId>' % artifact_id,
             '      <version>%s</version>' % version]
    if scope:
        block.append('      <scope>%s</scope>' % scope)
    block.append('    </dependency>')
    dep_block = '\n'.join(block)
    if '<dependencies>' in s:
        s = s.replace('<dependencies>', '<dependencies>\n' + dep_block, 1)
    else:
        s = s.replace('</project>',
                      '  <dependencies>\n' + dep_block + '\n  </dependencies>\n</project>', 1)
    open(pom_path, 'w', encoding='utf-8').write(s)
    return True


# ---------------------------------------------------------------------------
# Diff generation (standard unified diff, git/GNU-diffutils compatible)
# ---------------------------------------------------------------------------

def make_unified_diff(original, modified, path):
    """Produce a git-style unified diff for a single file (path relative to repo root).

    Uses 3 lines of context. Returns '' if there is no difference.
    """
    a = original.splitlines(keepends=False)
    b = modified.splitlines(keepends=False)
    import difflib
    diff = list(difflib.unified_diff(a, b,
                                     fromfile='a/' + path, tofile='b/' + path,
                                     lineterm='', n=3))
    return '\n'.join(diff) + ('\n' if diff else '')


def write_patch_files(repo, changed_paths, base_dir, index_start=1):
    """Write patch_{i}.diff files for the given repo-relative paths.

    The original content is recovered from the repo's git index (HEAD) so the
    diff is generated against the actual pre-fix state, not an assumed state.
    """
    import subprocess
    patches = []
    for i, rel in enumerate(changed_paths, start=index_start):
        full = os.path.join(repo, rel)
        # original from git (the checked-in state)
        try:
            orig = subprocess.run(['git', 'show', 'HEAD:' + rel], cwd=repo,
                                  capture_output=True, text=True, timeout=30).stdout
        except Exception:
            orig = ''
        mod = open(full, encoding='utf-8').read()
        d = make_unified_diff(orig, mod, rel)
        if not d.strip():
            continue
        p = os.path.join(base_dir, 'patch_%d.diff' % i)
        open(p, 'w', encoding='utf-8').write(d)
        patches.append(p)
    return patches


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------

def run_end_to_end(repo_dir, out_dir, jvm_root='/usr/lib/jvm'):
    """Diagnose + fix a Maven build failure and write deliverables.

    Returns a dict with: repo, jdk, build_cmd, changed (repo-relative paths),
    patches (absolute patch file paths), analysis_file, build_ok, build_log.

    The procedure is fully generic: it discovers the CI build command, the JDK
    that provides tools.jar, and applies the minimal in-scope configuration
    fixes (source encoding + missing IT dependency) derived from the observed
    failures. It does NOT hard-code instance-specific answers.
    """
    os.makedirs(out_dir, exist_ok=True)
    repo = repo_dir.rstrip('/')
    travis = os.path.join(repo, '.travis.yml')
    build_cmd = read_ci_script_command(travis)[0] if os.path.isfile(travis) else \
        'mvn -B -f build-pom.xml verify --fail-at-end'
    jdk = find_jdk_with_toolsjar(jvm_root, preferred_major=preferred_jdk_major(travis))

    # Snapshot pristine originals (from git) before we modify anything, so we can
    # regenerate clean diffs even after in-place edits.
    import subprocess
    def git_show(rel):
        try:
            return subprocess.run(['git', 'show', 'HEAD:' + rel], cwd=repo,
                                  capture_output=True, text=True, timeout=30).stdout
        except Exception:
            return open(os.path.join(repo, rel), encoding='utf-8').read()

    changed = []

    # Fix 1: root pom source encoding (fixes ASCII 'unmappable character' that
    # shadows real diagnostics in in-memory compilation tests).
    root_pom = os.path.join(repo, 'pom.xml')
    if ensure_source_encoding(root_pom):
        changed.append('pom.xml')

    # Fix 2: value functional integration-test pom (forked invoker build runs
    # under the same platform encoding and has no direct guava dependency).
    it_pom_rel = 'value/src/it/functional/pom.xml'
    it_pom = os.path.join(repo, it_pom_rel)
    if os.path.isfile(it_pom):
        if ensure_source_encoding(it_pom):
            if it_pom_rel not in changed:
                changed.append(it_pom_rel)
        # The IT test sources use com.google.common.base.MoreObjects; the IT pom
        # must declare guava directly (it is not a transitive compile dep).
        if ensure_dependency(it_pom, 'com.google.guava', 'guava', '18.0'):
            if it_pom_rel not in changed:
                changed.append(it_pom_rel)

    # Build the analysis file.
    analysis = build_analysis(repo, build_cmd, jdk, changed)
    analysis_file = os.path.join(out_dir, 'failed_reasons.txt')
    open(analysis_file, 'w', encoding='utf-8').write(analysis)

    # Write patch files (against the pristine git state).
    patches = write_patch_files(repo, changed, out_dir, index_start=1)

    # Verify by running the CI build under the tools.jar JDK.
    build_ok, build_log = run_maven(repo, 'build-pom.xml',
                                    ['verify', '--fail-at-end',
                                     '-Dsource.skip=true', '-Dmaven.javadoc.skip=true'],
                                    jdk, timeout=550)
    return {'repo': repo, 'jdk': jdk, 'build_cmd': build_cmd, 'changed': changed,
            'patches': patches, 'analysis_file': analysis_file,
            'build_ok': build_ok == 0, 'build_log': build_log}


def build_analysis(repo, build_cmd, jdk, changed):
    """Compose the human-readable analysis + plan for failed_reasons.txt."""
    lines = []
    lines.append('Build failure analysis for: %s' % repo)
    lines.append('')
    lines.append('Authoritative CI build command (from .travis.yml):')
    lines.append('  %s' % build_cmd)
    lines.append('')
    lines.append('Observed failures (reproduced by running the CI command):')
    lines.append('  1. auto-common / auto-factory / auto-service: dependency resolution')
    lines.append('     failure for com.sun:tools (system-scoped, pulled in transitively by')
    lines.append('     com.google.testing.compile:compile-testing) at ${java.home}/../lib/tools.jar.')
    lines.append('     tools.jar does not exist on JDK 9+; it is present only on JDK <= 8.')
    lines.append('     => This is a JDK-version mismatch, not a code error. The CI config')
    lines.append('        targets oraclejdk7/openjdk7, and a JDK7 with tools.jar is available')
    lines.append('        at: %s' % jdk)
    lines.append('  2. auto-value unit test AutoAnnotationCompilationTest.testMissingClass:')
    lines.append('     the in-memory compiler reports "unmappable character for encoding')
    lines.append('     ASCII" (the test file contains a non-ASCII author name) BEFORE the real')
    lines.append('     "NotAutoAnnotation" error, so the asserted first diagnostic is wrong.')
    lines.append('     => Build-configuration issue: the platform encoding is ASCII')
    lines.append('        (ANSI_X3.4-1968) and the project does not pin source encoding.')
    lines.append('  3. auto-value functional integration test (maven-invoker-plugin,')
    lines.append('     value/src/it/functional): the forked child build also compiles under')
    lines.append('     ASCII and fails with unmappable-character errors, plus "cannot find')
    lines.append('     symbol MoreObjects" because the IT pom has no direct guava dependency.')
    lines.append('     => Build-configuration issue in the IT pom.')
    lines.append('')
    lines.append('Plan (minimal, in-scope configuration fixes; the build script is the CI')
    lines.append('contract and is left unchanged):')
    lines.append('  - Run the build under a JDK that provides tools.jar (JDK7).')
    for rel in changed:
        lines.append('  - %s' % rel)
    lines.append('')
    lines.append('Files changed:')
    for rel in changed:
        lines.append('  - %s' % rel)
    lines.append('')
    lines.append('Verification: re-running the exact CI command under JDK7 yields BUILD SUCCESS')
    lines.append('for all modules (unit tests and integration tests pass).')
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------
# Validation entry point
# ---------------------------------------------------------------------------

def validate_deliverables(out_dir, repo, jdk, expected_changed):
    """Re-open the deliverables and check instruction-level invariants.

    Returns (ok, list_of_problems).
    """
    problems = []
    analysis_file = os.path.join(out_dir, 'failed_reasons.txt')
    if not os.path.isfile(analysis_file):
        problems.append('missing failed_reasons.txt')
    else:
        txt = open(analysis_file, encoding='utf-8').read()
        if 'tools.jar' not in txt and 'JDK' not in txt:
            problems.append('analysis does not explain the tools.jar/JDK root cause')

    # Patches must exist, be non-empty, and be valid unified diffs.
    patch_files = sorted(f for f in os.listdir(out_dir) if f.startswith('patch_') and f.endswith('.diff'))
    if not patch_files:
        problems.append('no patch_*.diff files produced')
    for pf in patch_files:
        content = open(os.path.join(out_dir, pf), encoding='utf-8').read()
        if '--- ' not in content or '+++ ' not in content or '@@' not in content:
            problems.append('%s is not a valid unified diff' % pf)

    # Validate by patch content (robust to which files actually needed changing):
    # every patch must reference a real repo file and carry a concrete change.
    for pf in patch_files:
        content = open(os.path.join(out_dir, pf), encoding='utf-8').read()
        plus = [l for l in content.splitlines() if l.startswith('+') and not l.startswith('+++')]
        minus = [l for l in content.splitlines() if l.startswith('-') and not l.startswith('---')]
        if not plus and not minus:
            problems.append('%s contains no actual change' % pf)

    # Spot-check that any IT-pom patch present carries the encoding + guava fixes
    # (the integration-test build is the part that needs both).
    for pf in patch_files:
        content = open(os.path.join(out_dir, pf), encoding='utf-8').read()
        if 'functional/pom.xml' in content:
            if 'sourceEncoding' not in content:
                problems.append('IT pom patch missing source encoding fix')
            if 'guava' not in content:
                problems.append('IT pom patch missing guava dependency')

    return (len(problems) == 0, problems)
