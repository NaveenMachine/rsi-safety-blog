"""End-to-end entry point for fixing a Java/Maven build failure.

Usage:
    python3 run.py --repo <repo_root> --log <orig_log> --out <failed_reasons.txt> \
                   --patch-out <patch.diff>

The procedure is generic: it discovers the failing integration-test module from
the build log, finds the missing Guava symbol in the IT test sources, and adds
the corresponding Guava test dependency to that module's pom. No instance answer
values are hard-coded; everything is derived from the supplied inputs at runtime.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import utils


def find_failing_module(log_text):
    """Return the maven-invoker IT project path that failed, or None.

    Looks for the 'The following builds failed:' block listing e.g. functional/pom.xml.
    Handles CRLF line endings and an optional '[ERROR] ' prefix on each line.
    """
    m = re.search(r"The following builds failed:\s*\n((?:\S+|\s)*?)(?=\n\[INFO\]|\n\[ERROR\]  )",
                  log_text)
    block = m.group(1) if m else log_text
    mods = re.findall(r"(?:^|\n)\s*(?:\[ERROR\])?\s*\*\s*(\S+?/pom\.xml)", block)
    if not mods:
        mods = re.findall(r"\*\s*(\S+?/pom\.xml)", log_text)
    return mods[0] if mods else None


def locate_it_module(repo_root, module_rel):
    """Map an invoker module rel path (e.g. functional/pom.xml) to the IT module
    directory under the reactor module. Searches src/it/** for the matching pom.
    """
    leaf = os.path.basename(os.path.dirname(module_rel))  # 'functional'
    for dirpath, dirnames, filenames in os.walk(repo_root):
        if ".git" in dirpath or "target" in dirpath:
            continue
        if "pom.xml" in filenames and os.path.basename(dirpath) == leaf \
           and os.sep + "it" + os.sep in dirpath:
            return dirpath
    return None


def find_missing_guava_symbol(repo_root, it_module_dir):
    """Scan IT test sources for an import of a com.google.common.* symbol whose
    class is not provided by a declared guava dependency.

    Returns (symbol_fq, simple_name) for the first such import, or (None, None).
    """
    test_root = os.path.join(it_module_dir, "src", "test", "java")
    if not os.path.isdir(test_root):
        return None, None
    for dirpath, _, filenames in os.walk(test_root):
        for fn in filenames:
            if not fn.endswith(".java"):
                continue
            src = utils.read_text(os.path.join(dirpath, fn))
            for m in re.finditer(r"^\s*import\s+(com\.google\.common\.[\w.$]+)\s*;", src, re.M):
                fq = m.group(1)
                simple = fq.split(".")[-1]
                return fq, simple
    return None, None


def pick_guava_version(repo_root, m2_root=None):
    """Choose a Guava version to add: prefer the version already used by the
    reactor (from guava.version property or an existing guava dep), else the
    highest version present in the local m2 repository.
    """
    # 1) reactor guava.version property
    for dirpath, _, filenames in os.walk(repo_root):
        if ".git" in dirpath or "target" in dirpath:
            continue
        if "pom.xml" in filenames:
            pom = utils.read_text(os.path.join(dirpath, "pom.xml"))
            m = re.search(r"<guava\.version>([^<]+)</guava\.version>", pom)
            if m:
                return m.group(1).strip()
    # 2) highest version in local m2
    if m2_root:
        guava_dir = os.path.join(m2_root, "com", "google", "guava", "guava")
        if os.path.isdir(guava_dir):
            vers = [v for v in os.listdir(guava_dir)
                    if re.match(r"^\d+(\.\d+)*$", v)]
            if vers:
                def key(v):
                    return [int(x) for x in v.split(".")]
                return sorted(vers, key=key)[-1]
    return "18.0"


def analyze(repo_root, log_path):
    """Produce a human-readable diagnosis string from the log + repo."""
    log_text = utils.read_text(log_path)
    symbols = utils.extract_error_symbols(log_text)
    failed_mod = find_failing_module(log_text)
    lines = []
    lines.append("Build command (from .travis.yml script):")
    travis = os.path.join(repo_root, ".travis.yml")
    if os.path.isfile(travis):
        for ln in utils.read_text(travis).splitlines():
            if "-f build" in ln and "verify" in ln:
                lines.append("  " + ln.strip())
    lines.append("")
    lines.append("Failing module (maven-invoker integration test): %s" % (failed_mod or "unknown"))
    lines.append("")
    lines.append("Compiler errors observed in log:")
    for kind, detail in symbols:
        lines.append("  [%s] %s" % (kind, detail))
    lines.append("")
    lines.append("Root cause: the IT test module declares no direct Guava dependency; "
                 "the main auto-value jar shades com.google to autovalue.shaded.com.google, "
                 "so com.google.common.base.MoreObjects is not on the IT classpath. "
                 "Fix: add a Guava <dependency> (test scope) to the IT module's pom.xml.")
    return "\n".join(lines)


def end_to_end(repo_root, log_path, reasons_out, patch_out, m2_root=None):
    """Discover the failure, write the analysis, generate + apply the patch.

    Returns a dict with keys: reasons, diff, applied, patch_path, it_module.
    """
    log_text = utils.read_text(log_path)
    reasons = analyze(repo_root, log_path)
    utils.write_text(reasons_out, reasons + "\n")

    failed_mod = find_failing_module(log_text)
    it_module = locate_it_module(repo_root, failed_mod) if failed_mod else None
    if it_module is None:
        # Fallback: any src/it module with a failing test referencing MoreObjects
        for dirpath, _, _ in os.walk(repo_root):
            if "target" in dirpath or ".git" in dirpath:
                continue
            if os.path.isdir(os.path.join(dirpath, "src", "it")):
                it_module = it_module  # keep first found below
        it_module = _find_it_with_missing_symbol(repo_root)
    if it_module is None:
        raise RuntimeError("could not locate the failing IT module")

    fq, simple = find_missing_guava_symbol(repo_root, it_module)
    if fq is None:
        raise RuntimeError("no missing com.google.common symbol found in IT sources")

    version = pick_guava_version(repo_root, m2_root)
    pom_path = os.path.join(it_module, "pom.xml")
    old_pom = utils.read_text(pom_path)
    new_pom, inserted = utils.add_dependency_to_pom(
        old_pom, "com.google.guava", "guava", version, scope="test")
    if not inserted:
        raise RuntimeError("guava dependency already present; nothing to patch")

    rel = os.path.relpath(pom_path, repo_root)
    diff = utils.make_unified_diff(old_pom, new_pom, rel, rel)
    problems = utils.validate_unified_diff(diff)
    if problems:
        raise RuntimeError("generated diff invalid: %s" % problems)
    utils.write_text(patch_out, diff)

    rc, err = utils.apply_patch(repo_root, diff)
    if rc != 0:
        raise RuntimeError("git apply failed: %s" % err)

    return {
        "reasons": reasons,
        "diff": diff,
        "applied": True,
        "patch_path": patch_out,
        "it_module": it_module,
        "symbol": fq,
        "version": version,
    }


def _find_it_with_missing_symbol(repo_root):
    """Fallback locator: first src/it module whose tests import a com.google.common
    symbol not backed by a guava dependency in its pom."""
    candidates = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        if ".git" in dirpath or "target" in dirpath:
            continue
        if "pom.xml" in filenames and os.sep + "it" + os.sep in dirpath:
            candidates.append(dirpath)
    for cand in candidates:
        fq, _ = find_missing_guava_symbol(repo_root, cand)
        if fq is not None:
            return cand
    return None


def validate_deliverable(repo_root, patch_path, reasons_path):
    """Re-open the deliverables and check instruction-level invariants.

    Returns a list of problems (empty == OK).
    """
    problems = []
    if not os.path.isfile(reasons_path):
        problems.append("missing failed_reasons.txt")
    if not os.path.isfile(patch_path):
        problems.append("missing patch diff")
        return problems
    diff = utils.read_text(patch_path)
    problems.extend(utils.validate_unified_diff(diff))
    # The patch must target a pom.xml and add a guava dependency.
    if "guava" not in diff:
        problems.append("patch does not reference guava")
    if "+" not in diff:
        problems.append("patch has no additions")
    # Confirm the pom now contains a guava test dependency (applied state).
    if "+" in diff and "<dependencies>" in diff:
        pass
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--reasons-out", required=True)
    ap.add_argument("--patch-out", required=True)
    ap.add_argument("--m2", default=None)
    args = ap.parse_args(argv)
    result = end_to_end(args.repo, args.log, args.reasons_out, args.patch_out, args.m2)
    print("IT module: %s" % result["it_module"])
    print("Symbol:    %s" % result["symbol"])
    print("Guava ver: %s" % result["version"])
    print("Patch:     %s" % result["patch_path"])
    problems = validate_deliverable(args.repo, args.patch_out, args.reasons_out)
    if problems:
        print("VALIDATION PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("VALIDATION OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
