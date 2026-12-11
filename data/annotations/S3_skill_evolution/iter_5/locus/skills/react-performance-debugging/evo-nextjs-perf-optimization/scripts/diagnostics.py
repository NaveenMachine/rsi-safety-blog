"""Diagnostics for a Next.js/React performance task.

These functions inspect source files and report the performance anti-patterns
that the task asks to fix. They are read-only and instance-agnostic: they
derive everything from the files present at runtime.
"""
import os
import re


def read_file(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def find_source_files(root, exts=(".ts", ".tsx")):
    """Return all source files under root (skipping node_modules/.next)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".next", ".git")]
        for fn in filenames:
            if fn.endswith(exts):
                out.append(os.path.join(dirpath, fn))
    return sorted(out)


def detect_sequential_awaits(source):
    """Count consecutive top-level `await x()` lines that could be parallelized.

    A heuristic: count the number of distinct `await <call>(` occurrences in the
    file. A file that awaits 3+ independent calls sequentially is a candidate.
    Returns the list of awaited call names.
    """
    calls = re.findall(r"await\s+([A-Za-z_][\w]*)\s*\(", source)
    return calls


def detect_awaited_analytics(source):
    """True if an analytics/logging call is awaited (should be fire-and-forget)."""
    for m in re.finditer(r"await\s+([A-Za-z_][\w]*)\s*\(", source):
        name = m.group(1).lower()
        if "analytic" in name or "log" in name or "telemetry" in name or "track" in name:
            return True
    return False


def detect_barrel_imports(source, package_names):
    """Return which of the given packages are imported via a bare barrel specifier."""
    found = []
    for pkg in package_names:
        # import ... from 'pkg' (bare) OR require('pkg')
        pat = re.compile(r"(?:import\s+[^;]*?from\s+|require\s*\(\s*)['\"]" + re.escape(pkg) + r"['\"]")
        if pat.search(source):
            found.append(pkg)
    return found


def detect_dynamic_import(source):
    """True if the file uses next/dynamic (code splitting)."""
    return bool(re.search(r"from\s+['\"]next/dynamic['\"]", source)) or bool(re.search(r"dynamic\s*\(", source))


def detect_memoization(source):
    """Report which memoization primitives are used in the file."""
    return {
        "React.memo": bool(re.search(r"React\.memo\b|\bmemo\b", source)),
        "useCallback": bool(re.search(r"useCallback\b", source)),
        "useMemo": bool(re.search(r"useMemo\b", source)),
    }


def has_data_testid(source, testid=None):
    """Return the set of data-testid values present (or check a specific one)."""
    ids = set(re.findall(r"data-testid=[\"']([^\"']+)[\"']", source))
    if testid is None:
        return ids
    return testid in ids


def has_performance_mark(source):
    """True if the file contains a performance.mark call."""
    return bool(re.search(r"performance\.mark\s*\(", source))
