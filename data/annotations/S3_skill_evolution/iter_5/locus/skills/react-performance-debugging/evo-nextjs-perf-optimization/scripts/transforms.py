"""Deterministic source transforms for Next.js/React performance.

Each function takes a file path, reads the source, applies ONE focused
optimization, and writes the result back. They are idempotent: running them
twice produces the same output. They operate on the CURRENT app source and
derive all decisions from the file contents (no hard-coded instance answers).
"""
import os
import re


def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------------------
# 1. Parallelize independent sequential awaits in a route/page body.
# ---------------------------------------------------------------------------
def parallelize_route_fetches(path, keep_awaited=()):
    """Rewrite a series of `const x = await f(...)` lines into a single
    `const [x, y, ...] = await Promise.all([...])` block, EXCEPT for calls
    whose names are in keep_awaited (those stay sequential, e.g. a dependent
    call that needs a prior result, or a fire-and-forget call).

    Returns (changed: bool, parallelized_names: list).
    """
    src = _read(path)
    lines = src.split("\n")
    # Identify the contiguous run of top-level `const NAME = await CALL(args);`
    pattern = re.compile(r"^(\s*)const\s+([A-Za-z_][\w]*)\s*=\s*await\s+([A-Za-z_][\w]*)\s*\(([^)]*)\)\s*;\s*$")

    i = 0
    changed = False
    out = []
    parallelized = []
    n = len(lines)
    while i < n:
        m = pattern.match(lines[i])
        if m:
            # collect the contiguous block
            block = []
            j = i
            while j < n:
                mm = pattern.match(lines[j])
                if not mm:
                    break
                call_name = mm.group(3)
                if call_name in keep_awaited:
                    break
                block.append((mm.group(1), mm.group(2), mm.group(3), mm.group(4)))
                j += 1
            if len(block) >= 2:
                indent = block[0][0]
                names = [b[1] for b in block]
                calls = ["%s(%s)" % (b[2], b[3]) for b in block]
                out.append("%sconst [%s] = await Promise.all([" % (indent, ", ".join(names)))
                for c in calls:
                    out.append("%s  %s," % (indent, c))
                out.append("%s]);" % indent)
                parallelized.extend(names)
                changed = True
                i = j
                continue
            # single await, leave as-is
        out.append(lines[i])
        i += 1
    if changed:
        _write(path, "\n".join(out))
    return changed, parallelized


# ---------------------------------------------------------------------------
# 2. Fire-and-forget a non-critical side-effect call.
# ---------------------------------------------------------------------------
def fire_and_forget(path, call_substr):
    """Remove `await ` from a call whose name contains call_substr (e.g. 'log',
    'analytics'), and attach a catch to avoid unhandled rejection.
    Returns True if modified."""
    src = _read(path)
    pat = re.compile(r"(\s*)await\s+((?:[A-Za-z_][\w]*)\s*\()")
    modified = False
    for m in re.finditer(r"await\s+([A-Za-z_][\w]*)\s*\(", src):
        if call_substr in m.group(1).lower():
            # Replace the specific occurrence
            start = m.start()
            end = m.end()
            # find matching close paren for the call to attach .catch
            depth = 0
            k = end - 1  # position of '('
            while k < len(src):
                if src[k] == "(":
                    depth += 1
                elif src[k] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            # src[start:end-1] is 'await name(' ... src[k] is the matching ')'
            original = src[start:k + 1]
            replacement = original[len("await "):].rstrip() + ".catch(() => {})"
            src = src[:start] + replacement + src[k + 1:]
            modified = True
            break
    if modified:
        _write(path, src)
    return modified


# ---------------------------------------------------------------------------
# 3. Wrap a named function component in React.memo.
# ---------------------------------------------------------------------------
def wrap_component_in_memo(path, component_name, import_react=True):
    """Wrap `export function NAME(...)` in React.memo and ensure React is
    imported. Returns True if modified."""
    src = _read(path)
    if re.search(r"React\.memo\s*\(", src):
        return False
    # find the export function declaration
    pat = re.compile(r"(export\s+function\s+" + re.escape(component_name) + r"\s*\()")
    m = pat.search(src)
    if not m:
        # maybe non-exported
        pat = re.compile(r"(function\s+" + re.escape(component_name) + r"\s*\()")
        m = pat.search(src)
    if not m:
        return False
    # Find the matching closing brace of the function body
    start = m.end() - 1  # position of '('
    # We need the function's opening '{' for the body. Scan to first '{'.
    brace = src.find("{", start)
    depth = 0
    k = brace
    while k < len(src):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    end_brace = k
    # Insert 'export const NAME = React.memo(' before and ')' after.
    # Replace 'export function NAME(' with 'function NAME(' and wrap.
    head = src[:m.start()]
    decl_and_body = src[m.start():end_brace + 1]
    tail = src[end_brace + 1:]
    # change 'export function NAME(' -> 'function NAME('
    decl_and_body = decl_and_body.replace("export function", "function", 1)
    new_src = head + "export const " + component_name + " = React.memo(" + decl_and_body + ");" + tail
    # ensure React import
    if import_react and not re.search(r"import\s+\*\s+as\s+React\s+from\s+['\"]react['\"]", src) \
            and not re.search(r"import\s+React\s+from\s+['\"]react['\"]", src):
        # add import at top after any 'use client' line
        if re.search(r"^'use client';", new_src, re.M):
            new_src = new_src.replace("'use client';", "'use client';\nimport * as React from 'react';", 1)
        else:
            new_src = "import * as React from 'react';\n" + new_src
    _write(path, new_src)
    return True


# ---------------------------------------------------------------------------
# 4. Stabilize a callback with useCallback (empty deps) using functional updater.
# ---------------------------------------------------------------------------
def stabilize_callback(path, handler_name):
    """Rewrite `const handler = (args) => { ... }` into a useCallback version.
    Ensures React is imported. Returns True if modified."""
    src = _read(path)
    if re.search(r"useCallback\s*\(", src):
        return False
    # Match: const NAME = ( ... ) => { ... }  (single statement arrow with block)
    pat = re.compile(r"(\s*)const\s+" + re.escape(handler_name) + r"\s*=\s*\(([^)]*)\)\s*=>\s*\{")
    m = pat.search(src)
    if not m:
        return False
    indent = m.group(1)
    args = m.group(2)
    # find matching close brace of the arrow body
    brace = src.find("{", m.end() - 1)
    depth = 0
    k = brace
    while k < len(src):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    body = src[brace + 1:k]
    new_decl = "%sconst %s = useCallback((%s) => {%s}, []);" % (indent, handler_name, args, body)
    src = src[:m.start()] + new_decl + src[k + 1:]
    if not re.search(r"useCallback\s*,", src):
        # add useCallback to the react import
        src = re.sub(r"import\s*\{([^}]*)\}\s*from\s*['\"]react['\"]",
                     lambda mm: "import { %s, useCallback } from 'react'" % (mm.group(1).strip() + ", ") if mm.group(1).strip() else "import { useCallback } from 'react'",
                     src, count=1)
    _write(path, src)
    return True


# ---------------------------------------------------------------------------
# 5. Wrap a derived computation in useMemo.
# ---------------------------------------------------------------------------
def wrap_in_usememo(path, var_name, deps):
    """Rewrite `const NAME = <expr>` (single line) into useMemo with deps.
    Returns True if modified."""
    src = _read(path)
    if re.search(r"useMemo\s*\(", src):
        return False
    pat = re.compile(r"^(\s*)const\s+" + re.escape(var_name) + r"\s*=\s*(.+);\s*$", re.M)
    m = pat.search(src)
    if not m:
        return False
    indent = m.group(1)
    expr = m.group(2)
    new_decl = "%sconst %s = useMemo(() => %s, [%s]);" % (indent, var_name, expr, ", ".join(deps))
    src = src[:m.start()] + new_decl + src[m.end():]
    if not re.search(r"useMemo\s*,", src):
        src = re.sub(r"import\s*\{([^}]*)\}\s*from\s*['\"]react['\"]",
                     lambda mm: "import { %s, useMemo } from 'react'" % (mm.group(1).strip() + ", ") if mm.group(1).strip() else "import { useMemo } from 'react'",
                     src, count=1)
    _write(path, src)
    return True


# ---------------------------------------------------------------------------
# 6. Replace an inline heavy component with a dynamic import.
# ---------------------------------------------------------------------------
def convert_to_dynamic_import(page_path, component_name, new_module_relpath):
    """In a page, replace `<Component .../>` usage of a heavy component with a
    `next/dynamic` import that loads it from new_module_relpath. The heavy
    component must live in a SEPARATE module file for the split to occur.

    This function only edits the PAGE: it removes the static import of the
    component (if present) and inserts a dynamic import. It does NOT move the
    component (call extract_component_to_module for that).
    Returns True if modified.
    """
    src = _read(page_path)
    if re.search(r"dynamic\s*\(", src):
        return False
    # Remove a static import line that imports this component
    src = re.sub(r"^\s*import\s*\{\s*" + re.escape(component_name) + r"\s*\}\s*from\s*['\"][^'\"]+['\"];\s*\n", "", src, flags=re.M)
    # Insert dynamic import after the last top-level import
    dyn = ("const %s = dynamic(() => import('%s'), {\n"
           "  loading: () => <div>Loading...</div>,\n"
           "});\n") % (component_name, new_module_relpath)
    # find end of import block
    lines = src.split("\n")
    last_import = -1
    for idx, ln in enumerate(lines):
        if re.match(r"^\s*import\s", ln):
            last_import = idx
    if last_import == -1:
        lines.append(dyn.rstrip("\n"))
    else:
        lines.insert(last_import + 1, dyn.rstrip("\n"))
    src = "\n".join(lines)
    _write(page_path, src)
    return True


def extract_component_to_module(page_path, component_name, target_module_path):
    """Move a top-level `function NAME(...) {...}` from page_path into
    target_module_path as an exported component. Removes it from the page.
    Returns True if extracted."""
    src = _read(page_path)
    pat = re.compile(r"^(function\s+" + re.escape(component_name) + r"\s*\()", re.M)
    m = pat.search(src)
    if not m:
        return False
    start = m.start()
    brace = src.find("{", m.end() - 1)
    depth = 0
    k = brace
    while k < len(src):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    end = k + 1
    comp_src = src[start:end]
    # ensure it's exported in the new module
    if not comp_src.startswith("export"):
        comp_src = "export " + comp_src
    # write target module (create dir)
    os.makedirs(os.path.dirname(target_module_path), exist_ok=True)
    with open(target_module_path, "w", encoding="utf-8") as fh:
        fh.write("'use client';\n\n" + comp_src + "\n")
    # remove from page
    src = src[:start] + src[end:]
    # collapse any resulting triple blank lines
    src = re.sub(r"\n{3,}", "\n\n", src)
    _write(page_path, src)
    return True
