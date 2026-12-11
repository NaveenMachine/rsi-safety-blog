"""Reusable helpers for diagnosing and fixing Maven multi-module build failures.

These functions are small and independently testable. They operate on a
supplied repository path and the *active* build entry point (a CI script or
POM), so they remain reusable across different repositories/instances.
"""
import os
import re
import subprocess


def run(cmd, cwd=None, env=None, timeout=600):
    """Run a shell command, return (exit_code, combined_output)."""
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    p = subprocess.run(
        ["bash", "-c", cmd], cwd=cwd, env=full_env, timeout=timeout,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    out = p.stdout.decode("utf-8", "replace")
    return p.returncode, out


def find_jdks():
    """Return a dict of {version_label: java_home} for installed JDKs."""
    base = "/usr/lib/jvm"
    found = {}
    if not os.path.isdir(base):
        return found
    for name in sorted(os.listdir(base)):
        p = os.path.join(base, name)
        if os.path.isdir(p) and os.path.exists(os.path.join(p, "bin", "java")):
            found[name] = p
    return found


def jdk_has_tools_jar(java_home):
    """True if the JDK provides a classic tools.jar (JDK <= 8 layout)."""
    return os.path.exists(os.path.join(java_home, "..", "lib", "tools.jar"))


def pick_jdk_for_build(travis_yml, jdks):
    """Pick the best JDK home for a build based on the jdk list in .travis.yml.

    Prefers a JDK that has tools.jar (needed by projects depending on
    com.sun:tools). Returns (label, java_home).
    """
    wanted = []
    if travis_yml and os.path.exists(travis_yml):
        text = open(travis_yml).read()
        m = re.search(r"^jdk:\s*\n((?:\s*-\s*\S+\n?)+)", text, re.MULTILINE)
        if m:
            wanted = [l.strip().lstrip("-").strip() for l in m.group(1).splitlines() if l.strip().startswith("-")]
    # score each installed jdk
    best = None
    for label, home in jdks.items():
        score = 0
        for w in wanted:
            wl = w.lower()
            if "jdk7" in wl or "1.7" in wl or "7.0" in wl or wl == "7":
                if re.search(r"java-7|jdk-?7|1\.7", label):
                    score += 10
            if "jdk8" in wl or "1.8" in wl or "8.0" in wl or wl == "8":
                if re.search(r"java-8|jdk-?8|1\.8", label):
                    score += 5
        if jdk_has_tools_jar(home):
            score += 3
        if best is None or score > best[2]:
            best = (label, home, score)
    return (best[0], best[1]) if best else (None, None)


def extract_build_command(travis_yml, section="script"):
    """Return the list of commands under a given section of .travis.yml."""
    if not travis_yml or not os.path.exists(travis_yql if False else travis_yml):
        return []
    text = open(travis_yml).read()
    lines = text.splitlines()
    cmds = []
    in_section = False
    indent = None
    for line in lines:
        stripped = line.strip()
        if re.match(r"^%s:" % section, line) and not line[0].isspace():
            in_section = True
            continue
        if in_section:
            if line and not line[0].isspace() and stripped.endswith(":"):
                break
            if stripped.startswith("-"):
                cmds.append(stripped.lstrip("-").strip())
    return cmds


def extract_pom_ref(cmd):
    """Return the -f <pom> argument from a maven command, if present."""
    m = re.search(r"-f\s+(\S+\.xml)", cmd)
    return m.group(1) if m else None


def parse_reactor_summary(log):
    """Parse the Maven Reactor Summary into {module: status} (in order)."""
    summary = {}
    in_summary = False
    for line in log.splitlines():
        if "Reactor Summary" in line:
            in_summary = True
            continue
        if in_summary:
            m = re.search(r"^(\S[\w\-\. /]+?)\s+\S+\s+\.{2,}\s+(\w+)\s+\[", line)
            if m:
                summary[m.group(1).strip()] = m.group(2)
    return summary


def extract_compile_errors(log):
    """Return a list of (file, line, col, message) for compiler errors.

    Handles both direct 'COMPILATION ERROR' blocks and invoker-streamed logs
    (lines prefixed by an outer '[INFO] ').
    """
    errors = []
    cleaned = []
    for line in log.splitlines():
        s = line
        s = re.sub(r"^\[INFO\]\s*", "", s)
        s = re.sub(r"^\[ERROR\]\s*", "", s)
        s = re.sub(r"^\[INFO\]\s*", "", s)
        cleaned.append(s)
    text = "\n".join(cleaned)
    pat = re.compile(r"(/[^\s]+\.java):\[(\d+),(\d+)\]\s+([A-Za-z][^\n]*)")
    for m in pat.finditer(text):
        errors.append((m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)))
    return errors


def missing_symbols(log):
    """Return the set of 'cannot find symbol' symbol names referenced."""
    syms = set()
    cleaned = re.sub(r"^\[(INFO|ERROR)\]\s*", "", log, flags=re.MULTILINE)
    for m in re.finditer(r"symbol:\s+\S+\s+(\w+)", cleaned):
        syms.add(m.group(1))
    for m in re.finditer(r"cannot find symbol\n\s*symbol:\s+(\S+)\s+(\w+)", cleaned):
        syms.add(m.group(2))
    return syms


def find_missing_guava_imports(repo, java_files):
    """For the given java files, return the set of com.google.common.* classes
    that are imported but likely not on the (test) classpath. We return the
    imported FQNs so the caller can decide which artifact provides them."""
    imports = set()
    for f in java_files:
        p = os.path.join(repo, f)
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            m = re.match(r"\s*import\s+(?:static\s+)?(com\.google\.common\.[\w.]+);", line)
            if m:
                imports.add(m.group(1))
    return imports


def pom_declares_artifact(pom_path, artifact_id, group_id=None):
    """True if the POM declares the given artifact (optionally checking group)."""
    if not pom_path or not os.path.exists(pom_path):
        return False
    text = open(pom_path).read()
    # crude but effective: find <dependency> blocks
    for block in re.findall(r"<dependency>.*?</dependency>", text, re.DOTALL):
        g = re.search(r"<groupId>\s*([^<]+?)\s*</groupId>", block)
        a = re.search(r"<artifactId>\s*([^<]+?)\s*</artifactId>", block)
        if a and a.group(1) == artifact_id and (group_id is None or (g and g.group(1) == group_id)):
            return True
    return False


def build_dependency_xml(group_id, artifact_id, version, scope=None):
    """Return a well-indented <dependency> XML snippet."""
    scope_xml = "\n      <scope>%s</scope>" % scope if scope else ""
    return (
        "    <dependency>\n"
        "      <groupId>%s</groupId>\n"
        "      <artifactId>%s</artifactId>\n"
        "      <version>%s</version>%s\n"
        "    </dependency>"
    ) % (group_id, artifact_id, version, scope_xml)


def add_dependency_to_pom(pom_path, group_id, artifact_id, version, scope=None, anchor_artifact=None):
    """Insert a dependency into a POM, before the anchor artifact's dependency
    (or before the last dependency) if not already present. Returns True if changed."""
    if pom_declares_artifact(pom_path, artifact_id, group_id):
        return False
    text = open(pom_path).read()
    dep = build_dependency_xml(group_id, artifact_id, version, scope)
    # find insertion point: before the line that opens the anchor dependency
    # block (so the new block aligns at the same indent), else before </dependencies>
    insert_idx = None
    if anchor_artifact:
        block_re = re.compile(r"<dependency>.*?</dependency>", re.DOTALL)
        for m in block_re.finditer(text):
            a = re.search(r"<artifactId>\s*([^<]+?)\s*</artifactId>", m.group(0))
            if a and a.group(1) == anchor_artifact:
                # find the start of the line that contains this block's <dependency>
                line_start = text.rfind("\n", 0, m.start()) + 1
                insert_idx = line_start
                break
    if insert_idx is None:
        m = re.search(r"</dependencies>", text)
        if not m:
            raise ValueError("no </dependencies> in %s" % pom_path)
        insert_idx = m.start()
    text = text[:insert_idx] + dep + "\n" + text[insert_idx:]
    open(pom_path, "w").write(text)
    return True



def check_file_references(repo, travis_yml):
    """Check that all -f <file> references in the CI script resolve to existing files.
    Returns a list of (command, missing_file) tuples for unresolved references."""
    problems = []
    if not travis_yml or not os.path.exists(travis_yml):
        return problems
    text = open(travis_yml).read()
    for cmd in extract_build_command(travis_yml, "install") + extract_build_command(travis_yml, "script"):
        pom_ref = extract_pom_ref(cmd)
        if pom_ref:
            full = os.path.join(repo, pom_ref)
            if not os.path.exists(full):
                problems.append((cmd, pom_ref))
    return problems

def make_diff(repo, before, after, relpath):
    """Produce a git-style unified diff for one file between before/after strings.

    Preserves original line endings so the output is a valid unified diff
    parseable by git apply / GNU patch / unidiff.
    """
    import difflib
    a = before.splitlines(True)
    b = after.splitlines(True)
    diff = list(difflib.unified_diff(a, b, fromfile="a/" + relpath,
                                     tofile="b/" + relpath))
    out = "".join(diff)
    if out and not out.endswith("\n"):
        out += "\n"
    return out
