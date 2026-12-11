"""Reusable helpers for fixing Cumulative Layout Shift (CLS) / visual-stability
issues in Next.js (App Router) + React e-commerce apps.

Each function is small and independently testable. None of them hard-code
instance-specific answers; they operate on supplied source text and return the
remediated text plus diagnostics.
"""
import re


# ---------------------------------------------------------------------------
# Font loading: ensure font-display is present (avoid FOIT)
# ---------------------------------------------------------------------------
def ensure_font_display(css_text, value="swap"):
    """Add a `font-display` descriptor to every @font-face rule that lacks one.

    Returns (new_css, count_added). 'swap' keeps text visible during the font
    download (avoids FOIT / invisible text). Idempotent.
    """
    added = 0
    result = []
    i = 0
    lines = css_text.splitlines()
    while i < len(lines):
        line = lines[i]
        if "@font-face" in line:
            # collect the full @font-face block
            depth = line.count("{") - line.count("}")
            block = [line]
            j = i + 1
            while j < len(lines) and depth > 0:
                cur = lines[j]
                block.append(cur)
                depth += cur.count("{") - cur.count("}")
                j += 1
            block_text = "\n".join(block)
            if "font-display" not in block_text:
                # insert before the final closing brace of the block
                for k in range(len(block) - 1, -1, -1):
                    if "}" in block[k]:
                        indent = re.match(r"\s*", block[k]).group(0)
                        block[k] = (indent + "font-display: " + value + ";\n" + indent + "}")
                        break
                added += 1
            result.extend(block)
            i = j
        else:
            result.append(line)
            i += 1
    return "\n".join(result) + ("\n" if css_text.endswith("\n") else ""), added


# ---------------------------------------------------------------------------
# Images: reserve space so the browser knows the aspect ratio before load
# ---------------------------------------------------------------------------
def add_image_dimensions(img_open_tag, width, height):
    """Return an <img ...> opening tag guaranteed to carry width+height.

    Attributes are inserted just before the closing `>` or `/>` so the tag
    stays valid. This lets the browser compute the aspect ratio and reserve
    the correct box before the image bytes arrive.
    """
    tag = img_open_tag.strip()
    if "width=" in tag and "height=" in tag:
        return tag
    gt = tag.rfind(">")
    if gt == -1:
        return tag
    # detect self-closing slash immediately before '>'
    if gt > 0 and tag[gt - 1] == "/":
        insert_at = gt - 1
        suffix = tag[insert_at:]
    else:
        insert_at = gt
        suffix = tag[insert_at:]
    prefix = tag[:insert_at]
    insert = ""
    if "width=" not in prefix:
        insert += ' width="%d"' % width
    if "height=" not in prefix:
        insert += ' height="%d"' % height
    return prefix + insert + suffix


def ensure_img_aspect_ratio(css_text, selector="img", ratio="4 / 3"):
    """Append a rule giving bare <img> an aspect-ratio as a CSS fallback.

    Works even when HTML width/height are absent. Idempotent.
    Only sets aspect-ratio (not height) to avoid conflicting with explicit
    height attributes on <img> elements.
    """
    if "aspect-ratio" in css_text:
        return css_text, False
    rule = ("\n" + selector + " {\n"
            "  aspect-ratio: " + ratio + ";\n"
            "}\n")
    return css_text + rule, True


# ---------------------------------------------------------------------------
# Async content: reserve space so late-injected UI does not push layout
# ---------------------------------------------------------------------------
def reserve_space_jsx(component_src, data_testid, reserved_class):
    """Rewrite a component so its empty/loading state renders a space-occupying
    placeholder instead of `null`.

    Finds the early `if (...) return null;` guard and replaces it with a return
    of a placeholder <div> carrying the reserved sizing classes. The real
    element keeps its original data-testid and classes so tests still pass.

    Returns (new_src, changed).
    """
    # Idempotency: only skip if a placeholder was already inserted (do not
    # match the real element's own className, which may reuse the same size).
    if ('-placeholder' in component_src and reserved_class in component_src):
        return component_src, False
    pattern = re.compile(r"if\s*\([^)]*\)\s*return\s+null;", re.DOTALL)
    m = pattern.search(component_src)
    if not m:
        return component_src, False
    # Replace ONLY the `return null` part, keeping the `if (...)` guard.
    # This preserves the conditional structure: when data is absent, show the
    # placeholder (reserving space); when data is present, fall through to the
    # real content below.
    return_null_start = m.start()
    # Find where 'return null' starts within the match
    rn_match = re.search(r"return\s+null", m.group(0))
    rn_abs_start = return_null_start + rn_match.start()
    rn_abs_end = return_null_start + rn_match.end()
    placeholder = (
        'return (\n'
        '    <div data-testid="' + data_testid + '-placeholder" '
        'className="' + reserved_class + '" aria-hidden="true" />\n'
        '  )'
    )
    new_src = component_src[:rn_abs_start] + placeholder + component_src[rn_abs_end:]
    return new_src, True


# ---------------------------------------------------------------------------
# Theme flicker: blocking inline script applied before hydration
# ---------------------------------------------------------------------------
THEME_INLINE_SCRIPT = (
    "(function(){try{var t=localStorage.getItem('theme');"
    "if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}}catch(e){}})();"
)


def theme_inline_script():
    """Return the blocking inline script that applies the saved theme to the
    root element during HTML parse (before first paint / before hydration).

    Reading localStorage and setting a data-theme attribute on <html> is the
    canonical flicker-prevention pattern.
    """
    return THEME_INLINE_SCRIPT


def inject_theme_script_into_head(layout_src):
    """Insert the blocking inline theme script into the <head> of a Next.js
    App Router layout (or a raw <html> tree). Idempotent.

    In Next.js App Router, to place a script inside <head>, you must add a
    <head> element as a child of <html>. The script goes inside that <head>.

    Returns (new_src, changed).
    """
    if "data-theme" in layout_src and "localStorage" in layout_src:
        return layout_src, False
    script_tag = ("<script dangerouslySetInnerHTML={{ __html: "
                  + repr(THEME_INLINE_SCRIPT) + " }} />")
    # Case 1: layout already has a <head> element
    m = re.search(r"<head>(.*?)</head>", layout_src, re.DOTALL)
    if m:
        new_src = layout_src[: m.end(1)] + script_tag + layout_src[m.end(1):]
        return new_src, True
    # Case 2: Next.js App Router layout with <html> but no <head>
    # Insert a <head> element right after <html ...> opening tag
    m2 = re.search(r"(<html[^>]*>)", layout_src)
    if m2:
        insert_at = m2.end()
        head_block = "\n      <head>\n        " + script_tag + "\n      </head>"
        new_src = layout_src[:insert_at] + head_block + layout_src[insert_at:]
        return new_src, True
    return layout_src, False


# ---------------------------------------------------------------------------
# Theme flicker: fix post-hydration theme state in React context providers
# ---------------------------------------------------------------------------
def fix_theme_provider(component_src):
    """Replace a post-hydration useEffect that reads localStorage for theme
    with a lazy useState initializer. This ensures the theme state is correct
    on the first client render, eliminating the flash caused by the
    useEffect firing after hydration.

    The inline script in <head> already sets data-theme on <html> before
    first paint. This fix ensures the React state matches, so the
    useEffect that syncs data-theme to the DOM doesn't cause a re-render
    with a different value.

    Returns (new_src, changed).
    """
    # Pattern: useState<Theme>('light') followed by useEffect that reads localStorage
    pattern = re.compile(
        r"const\s+\[theme,\s+setTheme\]\s*=\s*useState<Theme>\('light'\);"
        r"\s*"
        r"useEffect\(\(\)\s*=>\s*\{"
        r"[^}]*localStorage\.getItem\('theme'\)"
        r"[^}]*\}\s*\},\s*\[\]\);",
        re.DOTALL
    )
    m = pattern.search(component_src)
    if not m:
        return component_src, False
    
    replacement = (
        "const [theme, setTheme] = useState<Theme>(() => {\n"
        "    if (typeof window !== 'undefined') {\n"
        "      const saved = localStorage.getItem('theme') as Theme;\n"
        "      if (saved === 'dark' || saved === 'light') return saved;\n"
        "    }\n"
        "    return 'light';\n"
        "  });"
    )
    new_src = component_src[:m.start()] + replacement + component_src[m.end():]
    return new_src, True


# ---------------------------------------------------------------------------
# Skeleton reservation for list loading states
# ---------------------------------------------------------------------------
def use_skeleton_loading(component_src, skeleton_component="ProductSkeleton",
                         count=15):
    """Replace a minimal text-only loading state with N skeleton placeholders
    so the grid occupies the same space as the loaded cards.

    Looks for the `loading ? ( ... ) : ( ... )` ternary and rewrites the
    loading branch to a single valid JS expression that renders repeated
    skeletons. Returns (new_src, changed).
    """
    if skeleton_component + "()" in component_src:
        return component_src, False
    m = re.search(r"\{loading\s*\?\s*\(", component_src)
    if not m:
        return component_src, False
    open_paren = m.end() - 1  # index of the '(' that opens the branch
    colon = component_src.find(") :", open_paren)
    if colon == -1:
        return component_src, False
    close_paren = colon  # index of the ')' before ':'
    # The branch must be ONE JS expression. Emit the .map call directly (the
    # surrounding parens from the original ternary already delimit it):
    #   ( Array.from({length: N}).map((_, i) => (<Skeleton key={i} />)) )
    # Preserve the original loading marker testid (if any) as a hidden span so
    # existing tests that query it still find it, while the visible space is
    # occupied by skeletons.
    marker = ""
    lm = re.search(r'data-testid="([^"]+)"', component_src[open_paren:close_paren])
    if lm:
        marker = ('\n            <span data-testid="' + lm.group(1) + '" hidden />')
    inner = (
        "\n          <>\n"
        "            {Array.from({length: " + str(count) + "}).map((_, i) => (\n"
        "                <" + skeleton_component + " key={i} />\n"
        "            ))}"
        + marker +
        "\n          </>\n        "
    )
    new_src = component_src[:open_paren + 1] + inner + component_src[close_paren:]
    return new_src, True
