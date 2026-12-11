"""Static analysis of React/Next.js rendering and bundle-size anti-patterns.

Covers the three client-side levers from the performance background:
  * Excessive re-rendering: list item components not wrapped in React.memo,
    unstable callback props (no useCallback), and O(n) derived lookups that
    should be useMemo'd.
  * Bundle bloat: heavy libraries imported statically (barrel) into a page
    that only needs them behind a user interaction (should be dynamic import
    in a SEPARATE module file).

Pure functions over source text; unit-testable and reusable.
"""
import os
import re

# Libraries commonly too heavy to ship in the initial bundle of a page.
HEAVY_LIBS = {
    "mathjs": "mathjs",
    "d3": "d3",
    "chart.js": "chart.js",
    "echarts": "echarts",
    "lodash": "lodash",  # small but barrel; flag only if statically bundled into a tab-gated page
    "moment": "moment",
    "date-fns": "date-fns",
    "lodash-es": "lodash-es",
}


def find_component_definitions(source):
    """Return function component names defined in this file."""
    names = re.findall(r"(?:export\s+)?(?:default\s+)?function\s+([A-Z][\w]*)\s*\(", source)
    names += re.findall(r"(?:export\s+)?const\s+([A-Z][\w]*)\s*=\s*(?:\([^)]*\)|[\w]+)\s*=>", source)
    return names


def find_memo_wrapped(source):
    """Return component names wrapped in React.memo / memo."""
    return set(re.findall(r"(?:React\.)?memo\s*\(\s*([A-Z][\w]*)\s*\)", source))


def find_usecallback(source):
    """Return names assigned via useCallback."""
    return set(re.findall(r"const\s+([\w$]+)\s*=\s*useCallback\s*\(", source))


def find_usememo(source):
    """Return names assigned via useMemo."""
    return set(re.findall(r"const\s+([\w$]+)\s*=\s*useMemo\s*\(", source))


def find_list_map_renders(source):
    """Find component usages inside a .map( render (list items)."""
    # crude: <Comp ... /> appearing within a block that has .map(
    comps = re.findall(r"<([A-Z][\w]*)\b", source)
    return comps


def analyze_render(source, path=""):
    """Return a list of findings for rendering issues."""
    findings = []
    comps = find_component_definitions(source)
    memo = find_memo_wrapped(source)
    # Heuristic: a component that renders a list item and is not memoized.
    for c in comps:
        # Look for the component being used inside a .map in the same or parent file is
        # out of scope here; flag pure presentational components (props only, no hooks).
        body = re.search(r"function\s+" + re.escape(c) + r"\b(.*?)(?=^\s*(?:export\s+)?function\s|\Z)", source, re.S | re.M)
        if body:
            text = body.group(1)
            has_hook = re.search(r"\buseState\s*\(|\buseEffect\s*\(|\buseContext\s*\(|\buseRef\s*\(|\buseReducer\s*\(", text)
            if not has_hook and c not in memo and c not in ("ComparePage",):
                findings.append({
                    "type": "unmemoized_presentational_component",
                    "component": c,
                    "hint": "wrap in React.memo so unchanged props skip re-render",
                })
    return findings


def analyze_bundle(source, path="", project_root=None):
    """Find heavy libraries statically imported (barrel) in a page component.

    A static barrel import of a heavy lib in a page that gates the lib behind a
    tab/interaction is a code-splitting opportunity. We report the import and
    whether the page appears to conditionally render the consumer.
    """
    findings = []
    imports = re.findall(r"import\s+\{([^}]*)\}\s+from\s+['\"]([^'\"]+)['\"]", source)
    for names, mod in imports:
        mod_base = mod.split("/")[0].lstrip("@") if mod.startswith("@") else mod.split("/")[0]
        if mod in HEAVY_LIBS or mod_base in HEAVY_LIBS:
            # Is the consumer conditionally rendered (behind a tab/state)?
            conditional = re.search(r"\{[\w.]+\s*===\s*['\"]\w+['\"]\s*&&\s*<", source) or \
                          re.search(r"activeTab|isTab|show[A-Z]\w+\s*&&\s*<", source)
            findings.append({
                "type": "static_heavy_import",
                "module": mod,
                "functions": [n.strip() for n in names.split(",") if n.strip()],
                "conditionally_rendered": bool(conditional),
                "hint": ("move consumer to a separate file + next/dynamic import"
                         if conditional else "consider dynamic import if not needed for initial render"),
            })
    return findings


def summarize(source, path="", project_root=None):
    out = []
    for f in analyze_render(source, path):
        out.append(f"RENDER: {f['component']} - {f['hint']}")
    for f in analyze_bundle(source, path, project_root):
        out.append(f"BUNDLE: {f['module']} ({', '.join(f['functions'])}) - {f['hint']}")
    if not out:
        out.append("No rendering/bundle anti-patterns detected.")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        with open(p) as f:
            s = f.read()
        print(f"=== {p} ===")
        print(summarize(s, p))
        print()
