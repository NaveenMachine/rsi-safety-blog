---
name: evo-d3-stock-bubble
description: "Build a self-contained D3.js v6 single-page web app that visualizes stock data as a sector-clustered bubble chart (sized by market cap, ETFs uniform) plus a linked data table. Use when a task asks to render company stock descriptions + individual stock histories as an interactive bubble chart with tooltips, legend, and click-to-highlight linking between chart and table, delivered as index.html + js/ + css/ + data/."
---

# D3 v6 Stock Bubble Chart + Linked Table

Builds an offline, self-contained web app from a `stock-descriptions.csv`
(one row per stock: ticker, sector, full name, marketCap, ...) plus an
`indiv-stock/` directory of per-ticker price-history CSVs.

## Deliverable layout

```
output/index.html
output/js/d3.v6.min.js        # local D3 v6 (downloaded, not CDN)
output/js/visualization.js    # all D3 logic
output/css/style.css          # side-by-side layout, tooltip, highlight, table
output/data/...               # copied input data (stock-descriptions.csv + indiv-stock/)
```

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-d3-stock-bubble/scripts")
from utils import build_output, validate_output

DATA_DIR = "/root/data"
OUT_DIR = "/root/output"

paths = build_output(DATA_DIR, OUT_DIR)
print("Built:", paths)

ok, msgs = validate_output(OUT_DIR, DATA_DIR)
print("\n".join(msgs))
assert ok, "Validation failed"
print("\nAll checks passed.")
```

## Chart requirements encoded in the skill

- **Bubble sizing**: `d3.scaleSqrt` on market cap (area-proportional). ETFs
  (empty marketCap) get a fixed uniform radius so they are visible but distinct.
- **Sector clustering**: each sector is assigned a target (x, y) center arranged
  in a circle around the chart center; `forceX`/`forceY` pull each node toward its
  sector center so same-sector bubbles form tight, centered clusters.
- **No overlap**: `forceCollide` with radius = rendered radius + padding.
- **Labels**: ticker symbol as SVG `<text>` centered in each circle, updated every
  tick alongside the circles, with `pointer-events: none` so hover reaches the circle.
- **Tooltip**: HTML div, shown on mouseover with ticker/name/sector, follows cursor,
  hidden on mouseout. Suppressed entirely for ETFs (they lack these fields).
- **Legend**: HTML `<div id="legend">` with a colored swatch + sector name for every
  sector (more accessible than an SVG legend).
- **Table**: D3 data-join builds rows with columns Ticker symbol, Full company name,
  Sector, Market cap (formatted e.g. `1.64T`). Rows keyed by `data-ticker`.
- **Linking**: clicking a bubble or a row toggles a shared `selected` state that
  highlights both the circle and the matching table row (and clears the previous).
- **Side-by-side**: CSS flexbox `flex-direction: row` places the chart panel and the
  scrollable table panel horizontally.

## Small reusable functions (scripts/utils.py)

- `parse_stocks(csv_path)` -> list of `{ticker, sector, name, marketCap(float|None)}`
- `format_market_cap(value)` -> `'1.64T'` / `'5.93B'` / `'-'` for None
- `get_sectors(stocks)` -> sorted distinct sector names
- `generate_visualization_js()` / `generate_css()` / `generate_index_html()` -> file contents
- `fetch_d3(dest_path)` -> downloads D3 v6 (multi-CDN fallback), keeps existing valid file
- `copy_data(data_dir, output_data_dir)` -> copies CSV + indiv-stock files
- `build_output(data_dir, output_dir)` -> orchestrates all of the above
- `validate_output(output_dir, data_dir=None)` -> (ok, messages); fails closed

## Notes

- Serve over HTTP for browser use (file:// triggers CORS on `d3.csv`). For
  headless checks, `python3 -m http.server` in the output dir works.
- ETF individual-history files may be lowercase-named; `copy_data` copies every
  file as-is, so no ticker-name matching is required.
