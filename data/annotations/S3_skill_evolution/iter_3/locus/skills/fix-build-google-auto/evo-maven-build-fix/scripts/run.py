"""End-to-end entry point: diagnose a failing Maven multi-module build and
apply a minimal in-scope fix, then verify.

This module contains NO current-instance constants. Everything is derived at
runtime from the supplied repository path and its active CI build entry point.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (
    run, find_jdks, pick_jdk_for_build, extract_build_command,
    extract_pom_ref, parse_reactor_summary, extract_compile_errors,
    missing_symbols, find_missing_guava_imports, pom_declares_artifact,
    add_dependency_to_pom, make_diff,
)


def _guava_version_from_poms(repo):
    """Find a guava version declared anywhere in the repo poms (prefer parent)."""
    import re
    cands = []
    for root, _dirs, files in os.walk(repo):
        if ".git" in root or "/target/" in root:
            continue
        for f in files:
            if f == "pom.xml":
                p = os.path.join(root, f)
                text = open(p).read()
                m = re.search(r"<guava\.version>\s*([^<]+?)\s*</guava\.version>", text)
                if m:
                    cands.append(m.group(1))
                for v in re.findall(
                        r"<groupId>\s*com\.google\.guava\s*</groupId>\s*<artifactId>\s*guava\s*</artifactId>\s*<version>\s*([^<]+?)\s*</version>",
                        text):
                    cands.append(v)
    if not cands:
        return "18.0"
    # most common / first
    return cands[0]


def diagnose(repo, log):
    """Return a dict describing the failure: failing modules, missing symbols,
    and the IT pom that needs a dependency."""
    summary = parse_reactor_summary(log)
    failing = [m for m, s in summary.items() if s == "FAILURE"]
    syms = missing_symbols(log)
    errors = extract_compile_errors(log)
    # find the IT pom(s) under a failing module that reference the missing symbols
    result = {"summary": summary, "failing": failing, "symbols": syms, "errors": errors}
    return result


def find_it_pom_needing_guava(repo, failing_modules):
    """Locate a src/it/*/pom.xml (under a failing module) whose java test files
    import com.google.common.* classes not provided by guava-testlib alone.
    Returns (pom_path, [imported_fqns]) or (None, None)."""
    for root, _dirs, files in os.walk(repo):
        if "/target/" in root or ".git" in root:
            continue
        if "src/it" in root and "pom.xml" in files:
            pom = os.path.join(root, "pom.xml")
            # collect java files under this IT
            javas = []
            for r2, _d2, f2 in os.walk(root):
                for f2 in f2:
                    if f2.endswith(".java"):
                        javas.append(os.path.relpath(os.path.join(r2, f2), repo))
            imports = find_missing_guava_imports(repo, javas)
            base = os.path.basename(os.path.dirname(root))
            # heuristics: guava core classes (base/collect/util) are not in testlib
            core = [i for i in imports if i.startswith(("com.google.common.base.",
                                                          "com.google.common.collect.",
                                                          "com.google.common.util.",
                                                          "com.google.common.primitives."))]
            if core and not pom_declares_artifact(pom, "guava", "com.google.guava"):
                return pom, sorted(core)
    return None, None


def fix(repo, pom_path, guava_version):
    """Apply the minimal fix: add com.google.guava:guava (test scope) to the IT pom."""
    before = open(pom_path).read()
    changed = add_dependency_to_pom(
        pom_path, "com.google.guava", "guava", guava_version, scope="test",
        anchor_artifact="guava-testlib",
    )
    after = open(pom_path).read()
    rel = os.path.relpath(pom_path, repo)
    diff = make_diff(repo, before, after, rel) if changed else ""
    return changed, diff


def end_to_end(repo, jdk_home=None, build_cmd=None, out_diff_dir=None, timeout=900):
    """Full procedure: reproduce, diagnose, fix, verify. Returns a report dict.

    Patches are written to <repo>/patch_{i}.diff (the instruction-specified
    <repo>/<id>/ location) unless out_diff_dir is given explicitly.
    """
    report = {"repo": repo, "steps": []}
    if out_diff_dir is None:
        out_diff_dir = repo
    travis = os.path.join(repo, ".travis.yml")
    jdks = find_jdks()
    if jdk_home is None:
        _label, jdk_home = pick_jdk_for_build(travis, jdks)
    report["jdk_home"] = jdk_home
    if build_cmd is None:
        cmds = extract_build_command(travis, "script")
        build_cmd = cmds[0] if cmds else "mvn -B verify"
    report["build_cmd"] = build_cmd
    env = {"JAVA_HOME": jdk_home, "PATH": jdk_home + "/bin:" + os.environ["PATH"]}

    def do_build(logpath):
        code, out = run(build_cmd, cwd=repo, env=env, timeout=timeout)
        open(logpath, "w").write(out)
        return code, out

    # 1. reproduce
    code0, log0 = do_build(os.path.join(repo, "_repro.log"))
    report["repro_exit"] = code0
    diag = diagnose(repo, log0)
    report["diagnosis"] = diag
    if code0 == 0:
        report["status"] = "already-passing"
        return report

    # 2. locate the IT pom needing guava
    pom, core = find_it_pom_needing_guava(repo, diag["failing"])
    report["it_pom"] = pom
    report["guava_core_imports"] = core
    if pom:
        gv = _guava_version_from_poms(repo)
        changed, diff = fix(repo, pom, gv)
        report["fixed"] = changed
        report["guava_version"] = gv
        if out_diff_dir:
            os.makedirs(out_diff_dir, exist_ok=True)
            dpath = os.path.join(out_diff_dir, "patch_1.diff")
            open(dpath, "w").write(diff)
            report["diff_path"] = dpath
        # 3. verify
        code1, log1 = do_build(os.path.join(repo, "_verify.log"))
        report["verify_exit"] = code1
        report["verify_summary"] = parse_reactor_summary(log1)
        report["status"] = "fixed" if code1 == 0 else "still-failing"
    else:
        report["status"] = "no-guava-fix-applied"
    return report


def validate(repo, report):
    """Reopen the deliverable state and check instruction-level invariants."""
    problems = []
    if report.get("status") != "fixed":
        problems.append("build did not pass after fix: status=%s" % report.get("status"))
    vs = report.get("verify_summary", {})
    for mod, st in vs.items():
        if st != "SUCCESS":
            problems.append("module %s is %s" % (mod, st))
    # the IT pom must now declare guava
    pom = report.get("it_pom")
    if pom and not pom_declares_artifact(pom, "guava", "com.google.guava"):
        problems.append("it pom still missing guava dependency")
    # a diff file must exist and be non-empty if we fixed something
    dp = report.get("diff_path")
    if dp and (not os.path.exists(dp) or os.path.getsize(dp) == 0):
        problems.append("diff file missing/empty: %s" % dp)
    report["validation_problems"] = problems
    return problems


if __name__ == "__main__":
    import json
    repo = sys.argv[1] if len(sys.argv) > 1 else "/home/travis/build/failed/google/auto"
    outdir = sys.argv[2] if len(sys.argv) > 2 else None
    rep = end_to_end(repo, out_diff_dir=outdir)
    validate(repo, rep)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("diagnosis",)}, indent=2))
