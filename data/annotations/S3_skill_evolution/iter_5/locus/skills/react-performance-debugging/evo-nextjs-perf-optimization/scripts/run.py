"""End-to-end orchestrator for the Next.js performance optimization task."""
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import transforms as T
import validate as V

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

def _p(app_root, *parts):
    return os.path.join(app_root, *parts)

def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()

def _write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)

def optimize_products_route(path):
    if not os.path.exists(path):
        return "missing"
    T.parallelize_route_fetches(path, keep_awaited=("logAnalyticsToService",))
    T.fire_and_forget(path, "analytics")
    T.fire_and_forget(path, "log")
    return "optimized"

def optimize_checkout_route(path):
    if not os.path.exists(path):
        return "missing"
    src = _read(path)
    if "userPromise" in src and "profilePromise" in src:
        return "already_optimal"
    marker = "const [user, config] = await Promise.all(["
    if marker not in src:
        return "no_match"
    start = src.index(marker)
    end_marker = "fetchProfileFromService(user.id);"
    end = src.index(end_marker, start) + len(end_marker)
    old_block = src[start:end]
    new_block = (
        "const userPromise = fetchUserFromService();\n"
        "  const configPromise = fetchConfigFromService();\n"
        "  const profilePromise = userPromise.then((u) => fetchProfileFromService(u.id));\n"
        "  const [user, config, profile] = await Promise.all([userPromise, configPromise, profilePromise]);"
    )
    src = src.replace(old_block, new_block)
    _write(path, src)
    return "chained_profile_off_user"

def optimize_homepage(path):
    if not os.path.exists(path):
        return "missing"
    changed, names = T.parallelize_route_fetches(path, keep_awaited=())
    return "parallelized" if changed else "already_parallel"

def rewrite_product_card(path):
    if not os.path.exists(path):
        return "missing"
    tmpl = os.path.join(ASSETS_DIR, "ProductCard.tsx")
    _write(path, _read(tmpl))
    return "rewritten_memo"

def rewrite_product_list(path):
    if not os.path.exists(path):
        return "missing"
    tmpl = os.path.join(ASSETS_DIR, "ProductList.tsx")
    _write(path, _read(tmpl))
    return "rewritten_memoized"

def optimize_compare(app_root):
    page = _p(app_root, "src", "app", "compare", "page.tsx")
    adv = _p(app_root, "src", "app", "compare", "AdvancedAnalysis.tsx")
    if not os.path.exists(page):
        return "missing"
    src = _read(page)
    if "next/dynamic" in src and "AdvancedAnalysis" in src and os.path.exists(adv):
        return "already_split"
    marker = "function AdvancedAnalysis"
    if marker not in src:
        return "advanced_not_found"
    start = src.index(marker)
    # Find the function body opening brace (the { after the closing ) of params)
    paren_close = src.index(")", start)
    brace = src.index("{", paren_close)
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
    body = src[start:end]
    q = chr(39)  # single quote
    adv_src = (
        "// src/app/compare/AdvancedAnalysis.tsx\n" +
        "// Heavy statistical analysis (mathjs) - code-split via next/dynamic.\n" +
        q + "use client" + q + ";\n\n" +
        "import { mean, std, median, quantileSeq, variance } from " + q + "mathjs" + q + ";\n" +
        "import { sortBy } from " + q + "lodash" + q + ";\n\n" +
        "interface Product {\n" +
        "  id: string;\n  name: string;\n  price: number;\n  category: string;\n" +
        "  rating: number;\n  reviews: number;\n  inStock: boolean;\n}\n\n" +
        "export default function " + body[len("function "):] + "\n"
    )
    _write(adv, adv_src)
    new_src = src[:start] + src[end:]
    # Remove mathjs import line
    for line in new_src.split("\n"):
        if "mathjs" in line and "import" in line:
            new_src = new_src.replace(line + "\n", "")
            break
    # Add next/dynamic import
    dyn_import = "import dynamic from " + q + "next/dynamic" + q + ";\n"
    if dyn_import not in new_src:
        new_src = new_src.replace("import { groupBy", dyn_import + "import { groupBy", 1)
    # Add dynamic component declaration
    if "const AdvancedAnalysis = dynamic" not in new_src:
        decl = "\nconst AdvancedAnalysis = dynamic(() => import(" + q + "./AdvancedAnalysis" + q + "), {\n  loading: () => <div>Loading...</div>,\n});\n"
        new_src = new_src.replace("interface Product {", decl + "\ninterface Product {", 1)
    _write(page, new_src)
    return "split"

def optimize(app_root, skip_build=False):
    log = []
    log.append("products route: %s" % optimize_products_route(_p(app_root, "src", "app", "api", "products", "route.ts")))
    log.append("checkout route: %s" % optimize_checkout_route(_p(app_root, "src", "app", "api", "checkout", "route.ts")))
    log.append("homepage: %s" % optimize_homepage(_p(app_root, "src", "app", "page.tsx")))
    log.append("ProductCard: %s" % rewrite_product_card(_p(app_root, "src", "components", "ProductCard.tsx")))
    log.append("ProductList: %s" % rewrite_product_list(_p(app_root, "src", "components", "ProductList.tsx")))
    log.append("compare: %s" % optimize_compare(app_root))
    ok, report = V.validate_all(app_root, do_build=not skip_build)
    return log, ok, report

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("app_root")
    ap.add_argument("--skip-build", action="store_true")
    args = ap.parse_args()
    log, ok, report = optimize(args.app_root, skip_build=args.skip_build)
    print("=== OPTIMIZATION LOG ===")
    for line in log:
        print(" -", line)
    print("\n=== VALIDATION REPORT ===")
    import json
    print(json.dumps(report, indent=2, default=str))
    print("\nALL PASSED:", ok)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
