"""Static analysis of asynchronous fetch patterns in Next.js/Node source.

Detects three anti-patterns and the correct shapes:
  1. Sequential waterfall: independent calls awaited one after another
     (should be Promise.all).
  2. Fire-and-forget misuse: telemetry/analytics awaited on the critical path.
  3. Dependent fetch: a call whose argument depends on a prior result must NOT
     be placed in the same Promise.all as its prerequisite.

Pure functions over source text; unit-testable and reusable.
"""
import re

SIDE_EFFECT_HINTS = re.compile(
    r"(analytics|telemetry|log|track|metric|event|audit|beacon|instrument)", re.I
)

_AWAIT_RE = re.compile(r"\bawait\s+([A-Za-z_$][\w$]*)\s*\(")
_ALL_RE = re.compile(r"\bPromise\.all(?:Settled)?\s*\(")


def _track_all_spans(source):
    """Return a set of line numbers that fall inside a Promise.all( ... ) argument list."""
    in_group_lines = set()
    depth = 0            # generic bracket depth
    all_open_depth = None
    lines = source.splitlines()
    for i, line in enumerate(lines, start=1):
        # detect a Promise.all( opening on this line
        m = _ALL_RE.search(line)
        if m:
            # depth before this line's own parens
            all_open_depth = depth
        # process the line char by char to track depth and group membership
        for ch in line:
            if ch == "(":
                depth += 1
                if all_open_depth is not None and depth > all_open_depth:
                    in_group_lines.add(i)
            elif ch == ")":
                if all_open_depth is not None and depth == all_open_depth + 1:
                    # closing the all( itself
                    all_open_depth = None
                depth -= 1
        if all_open_depth is None:
            continue
        # if the all( was opened and closed on the same line, depth returns to all_open_depth
        if depth <= all_open_depth and all_open_depth is not None:
            all_open_depth = None
    return in_group_lines


def extract_top_level_awaits(source):
    """Return a list of (line_no, call_name, in_promise_all) for `await call(`.

    in_promise_all is True when the await is inside a Promise.all([...]) argument
    list (i.e., already part of a parallel group).
    """
    in_group = _track_all_spans(source)
    results = []
    for i, line in enumerate(source.splitlines(), start=1):
        for m in _AWAIT_RE.finditer(line):
            results.append((i, m.group(1), i in in_group))
    return results


def is_side_effect_call(name):
    return bool(SIDE_EFFECT_HINTS.search(name))


def _assigned_var_for_call(source, call_name):
    """Return the variable name assigned from `await call_name(...)`, if any."""
    m = re.search(r"(?:const|let|var)\s+(\w+)\s*=\s*await\s+" + re.escape(call_name) + r"\s*\(", source)
    return m.group(1) if m else None


def find_sequential_waterfall(source):
    """Detect 2+ consecutive top-level awaited calls that are independent.

    Returns a list of dicts: calls, lines, has_dependency, should_parallelize.
    A call is dependent if its arguments reference a variable assigned by an
    earlier call in the same chain.
    """
    top = [a for a in extract_top_level_awaits(source) if not a[2]]
    chains = []
    cur = []
    prev_line = None
    for line_no, name, _ in top:
        if prev_line is not None and line_no - prev_line <= 3:
            cur.append((line_no, name))
        else:
            if len(cur) >= 2:
                chains.append(cur)
            cur = [(line_no, name)]
        prev_line = line_no
    if len(cur) >= 2:
        chains.append(cur)

    findings = []
    for chain in chains:
        lines = source.splitlines()
        dep = False
        for idx in range(1, len(chain)):
            call_line_no, _ = chain[idx]
            line_text = lines[call_line_no - 1]
            for prev_line_no, prev_name in chain[:idx]:
                var = _assigned_var_for_call(source, prev_name)
                if var and re.search(r"\b" + re.escape(var) + r"\b", line_text):
                    dep = True
        findings.append({
            "calls": [n for _, n in chain],
            "lines": [l for l, _ in chain],
            "has_dependency": dep,
            "should_parallelize": (len(chain) >= 2 and not dep),
        })
    return findings


def find_awaited_side_effects(source):
    out = []
    for line_no, name, in_group in extract_top_level_awaits(source):
        if is_side_effect_call(name) and not in_group:
            out.append({"line": line_no, "call": name})
    return out


def summarize(source):
    wf = find_sequential_waterfall(source)
    se = find_awaited_side_effects(source)
    lines = []
    for w in wf:
        if w["should_parallelize"]:
            lines.append("SEQUENTIAL WATERFALL at lines {} -> use Promise.all: {}".format(w["lines"], w["calls"]))
        elif w["has_dependency"]:
            lines.append("DEPENDENT CHAIN at lines {} -> chain dependent call off prerequisite, parallelize the rest: {}".format(w["lines"], w["calls"]))
    for s in se:
        lines.append("AWAITED SIDE EFFECT at line {}: {} -> fire-and-forget (do not await)".format(s["line"], s["call"]))
    if not lines:
        lines.append("No fetch anti-patterns detected.")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        with open(path) as f:
            src = f.read()
        print("=== {} ===".format(path))
        print(summarize(src))
        print()
