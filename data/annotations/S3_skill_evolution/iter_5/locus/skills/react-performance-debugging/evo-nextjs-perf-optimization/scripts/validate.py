"""Validation for the Next.js performance task.

Structural + behavioral checks that fail closed when an optimization or a
required constraint is not actually present in the current artifact.
"""
import os
import re
import subprocess
import sys

from diagnostics import (
    read_file, detect_sequential_awaits, detect_awaited_analytics,
    detect_barrel_imports, detect_dynamic_import, detect_memoization,
    has_data_testid, has_performance_mark, find_source_files,
)


def check_no_sequential_waterfall(app_root):
    """No server file should await 3+ calls in a plain sequential run (no
    Promise.all). Returns list of offending files."""
    offenders = []
    for f in find_source_files(os.path.join(app_root, "src")):
        src = read_file(f)
        # only consider files that look like routes/pages (have export or 'use client')
        if "route.ts" in f or ("page.tsx" in f):
            # count sequential awaits that are NOT inside a Promise.all
            # Heuristic: if there are >=3 `await name(` and no Promise.all, flag.
            awaits = detect_sequential_awaits(src)
            has_promise_all = "Promise.all" in src
            # dependent chains (Promise.all + one chained await) are OK
            if len(awaits) >= 3 and not has_promise_all:
                offenders.append(f)
    return offenders


def check_analytics_not_awaited(app_root):
    """Analytics/log calls must not be awaited. Returns offending files."""
    offenders = []
    for f in find_source_files(os.path.join(app_root, "src")):
        if "route.ts" in f:
            if detect_awaited_analytics(read_file(f)):
                offenders.append(f)
    return offenders


def check_memoization(app_root):
    """ProductCard must be memoized; ProductList must use useCallback+useMemo.
    Returns dict of checks."""
    card = os.path.join(app_root, "src", "components", "ProductCard.tsx")
    plist = os.path.join(app_root, "src", "components", "ProductList.tsx")
    result = {}
    if os.path.exists(card):
        m = detect_memoization(read_file(card))
        result["card_memo"] = m["React.memo"]
    else:
        result["card_memo"] = False
    if os.path.exists(plist):
        m = detect_memoization(read_file(plist))
        result["list_usecallback"] = m["useCallback"]
        result["list_usememo"] = m["useMemo"]
    else:
        result["list_usecallback"] = False
        result["list_usememo"] = False
    return result


def check_compare_dynamic_import(app_root):
    """Compare page must use next/dynamic and the heavy component must live in a
    separate module. Returns dict."""
    page = os.path.join(app_root, "src", "app", "compare", "page.tsx")
    result = {"page_dynamic": False, "separate_module": False}
    if os.path.exists(page):
        src = read_file(page)
        result["page_dynamic"] = detect_dynamic_import(src)
        # separate module: an import('...') pointing to a file that exists
        m = re.search(r"import\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", src)
        if m:
            spec = m.group(1)
            base = os.path.dirname(page)
            candidate = os.path.normpath(os.path.join(base, spec))
            for ext in ("", ".tsx", ".ts"):
                if os.path.exists(candidate + ext):
                    result["separate_module"] = True
                    break
    return result


def check_constraints_preserved(app_root):
    """Required data-testid attrs and performance.mark must still be present.
    Returns dict of booleans."""
    card = os.path.join(app_root, "src", "components", "ProductCard.tsx")
    plist = os.path.join(app_root, "src", "components", "ProductList.tsx")
    cpage = os.path.join(app_root, "src", "app", "compare", "page.tsx")
    result = {}
    if os.path.exists(card):
        cs = read_file(card)
        result["card_add_to_cart_testid"] = bool(re.search(r"data-testid=\{?\`?add-to-cart", cs))
        result["card_performance_mark"] = has_performance_mark(cs)
    else:
        result["card_add_to_cart_testid"] = False
        result["card_performance_mark"] = False
    if os.path.exists(plist):
        result["list_cart_count_testid"] = has_data_testid(read_file(plist), "cart-count")
    else:
        result["list_cart_count_testid"] = False
    # advanced-content testid must exist SOMEWHERE (page or extracted module)
    found_adv = False
    for f in find_source_files(os.path.join(app_root, "src")):
        if has_data_testid(read_file(f), "advanced-content"):
            found_adv = True
            break
    result["advanced_content_testid"] = found_adv
    if os.path.exists(cpage):
        cs = read_file(cpage)
        result["compare_tab_testids"] = has_data_testid(cs, "tab-overview") and has_data_testid(cs, "tab-advanced")
    else:
        result["compare_tab_testids"] = False
    return result


def run_build(app_root, timeout=180):
    """Run `npm run build` in app_root. Returns (ok: bool, tail: str)."""
    try:
        proc = subprocess.run(
            ["npm", "run", "build"], cwd=app_root, capture_output=True, text=True, timeout=timeout
        )
        tail = (proc.stdout + "\n" + proc.stderr)[-3000:]
        return proc.returncode == 0, tail
    except subprocess.TimeoutExpired:
        return False, "BUILD TIMEOUT"
    except Exception as e:  # noqa
        return False, str(e)


def validate_all(app_root, do_build=True):
    """Run every check; return (all_passed: bool, report: dict)."""
    report = {}
    report["no_waterfall"] = check_no_sequential_waterfall(app_root)
    report["analytics_not_awaited"] = check_analytics_not_awaited(app_root)
    report["memoization"] = check_memoization(app_root)
    report["compare_dynamic"] = check_compare_dynamic_import(app_root)
    report["constraints"] = check_constraints_preserved(app_root)

    ok = True
    # waterfall / analytics
    if report["no_waterfall"]:
        ok = False
    if report["analytics_not_awaited"]:
        ok = False
    # memoization
    mem = report["memoization"]
    if not (mem.get("card_memo") and mem.get("list_usecallback") and mem.get("list_usememo")):
        ok = False
    # compare
    cd = report["compare_dynamic"]
    if not (cd.get("page_dynamic") and cd.get("separate_module")):
        ok = False
    # constraints
    cons = report["constraints"]
    for key, val in cons.items():
        if not val:
            ok = False

    if do_build:
        build_ok, tail = run_build(app_root)
        report["build_ok"] = build_ok
        report["build_tail"] = tail
        if not build_ok:
            ok = False
    return ok, report
