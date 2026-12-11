---
name: evo-d3-stock-viz
description: "Build a self-contained D3.js v6 single-page web app that renders a sector-clustered bubble chart (force simulation, sqrt area sizing, ETF uniform sizing, in-bubble ticker labels, HTML tooltip, HTML legend) side by side with a 50-row data table, with click-to-highlight linking between bubbles and rows. Use when the task asks to visualize stock/company data with D3 v6 as an offline index.html + js/css/data bundle."
---

# D3 v6 Stock Bubble Chart + Table Web App

Builds a self-contained, offline D3.js v6 web app from a stock-descriptions CSV
and an optional per-stock price-history directory.

## What it produces (deliverable layout)

```
<out>/index.html
<out>/css/style.css
<out>/js/d3.v6.min.js        # local D3 v6 (NO CDN)
<out>/js/visualization.js
<out>/js/data.js                    # embedded records (file:// fallback)
<out>/data/stock-descriptions.csv   # copied from input
<out>/data/indiv-stock/*.csv        # copied from input
<out>/data/stocks.json              # normalized records (derived)
```

## Requirements the implementation satisfies

- Bubble chart + data table arranged **side by side** (CSS flex row).
- Bubble **area** sized by market cap via `d3.scaleSqrt` (area-proportional).
- ETFs (records with **no market cap**) get a **uniform default radius**.
- Bubbles colored by sector (`d3.scaleOrdinal`), clustered by sector using
  **`forceX`/`forceY`** with per-sector target centers; centers distributed on
  a grid so clusters stay centered and close together.
- **`forceCollide`** prevents overlap (radius accessor matches rendered radius).
- Each bubble labeled with its **ticker** (SVG `<text>`, `pointer-events:none`).
- **HTML tooltip** (`#tooltip` div, `.visible` class) showing ticker, full name,
  sector — **suppressed for ETFs** (no marketCap/country/website).
- **HTML legend** (`#legend` div, one item per sector, swatch + label).
- Table lists **all** stocks: Ticker symbol, Full company name, Sector, Market
  cap (formatted e.g. `1.64T`); missing market cap shows `-`.
- **Click-to-highlight linking**: clicking a bubble highlights its table row and
  vice-versa (shared `selectedTicker` state, `.selected` class).
- Data loaded with `d3.csv` over HTTP; **falls back to an embedded `js/data.js`**
  (`window.__STOCKS__`) if the CSV fetch fails, so the app also renders when opened
  directly via `file://`. All assets local so it works offline.

## Run it (fresh-agent entry point)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-d3-stock-viz/scripts")
from build import build_app, validate_app

# 1) Obtain a local D3 v6 library file (download once, or supply an existing one).
#    If you already have one, pass its path as d3_js_path.
d3_js_path = "/tmp/d3.v6.min.js"   # ensure this exists (see note below)

# 2) Build the full deliverable from the supplied inputs.
written = build_app(
    src_csv="/root/data/stock-descriptions.csv",
    indiv_dir="/root/data/indiv-stock",
    out_dir="/root/output",
    d3_js_path=d3_js_path,
)

# 3) Validate the deliverable against instruction-level invariants.
ok, problems = validate_app("/root/output", "/root/data/stock-descriptions.csv")
print("VALIDATE", "OK" if ok else "FAIL", problems)
assert ok, problems
```

Obtaining the D3 library: `curl -sSL -o /tmp/d3.v6.min.js
https://cdn.jsdelivr.net/npm/d3@6.7.0/dist/d3.min.js` (or reuse a local copy).
`build_app` copies it to `js/d3.v6.min.js`. If `d3_js_path` is None, the builder
skips that copy — provide a real D3 file so the app is self-contained.

To preview: `cd /root/output && python3 -m http.server 8000` then open
`http://localhost:8000/index.html`.

## Helper functions (scripts/utils.py)

- `load_stocks(csv_path)` -> list of normalized dicts
  (`ticker, sector, name, marketCap:float|None, country, website, is_etf`).
  Empty market cap -> `None` (not 0); `is_etf` derived from missing market cap.
- `unique_sectors(records)` -> sectors in first-seen order.
- `format_market_cap(value)` -> `"1.64T"` / `"193B"` / `"-"` for None.
- `sector_color(sector, sectors)` -> consistent palette color.
- `to_json(records)` -> JSON string.

## Key invariants (validate_app checks these)

- All required files exist; `js/d3.v6.min.js` is a real (non-tiny) D3 bundle.
- `visualization.js` uses `forceSimulation`, `forceCollide`, `forceX`, `forceY`,
  `scaleSqrt`, `d3.csv`, and defines `stock-row`, `legend`, `tooltip`, `selected`.
- `index.html` loads the **local** assets and references **no CDN**.
- `style.css` uses flex layout, `.selected` highlight, `.tooltip`.
- Copied CSV row count matches the source; `data/indiv-stock` is populated.

## Notes / gotchas

- Serve over HTTP (not `file://`) so `d3.csv` can load the data.
- Collision radius must equal rendered radius or bubbles overlap.
- Initialize nodes near their cluster center for fast, stable convergence.
- Keep text labels `pointer-events:none` so hover/click reach the circle.
- Suppress the tooltip for ETFs (missing market cap) rather than showing blanks.
