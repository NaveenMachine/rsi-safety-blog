---
name: evo-d3-bubble-stock-viz
description: "Build a self-contained D3.js v6 single-page web app that visualizes stock data as a force-simulated, sector-clustered bubble chart (sized by market cap, ETFs uniform) next to a data table, with HTML legend, hover tooltips (suppressed for ETFs), and click-to-highlight linking between the chart and the table. Use when the task asks to visualize a stock-descriptions CSV plus individual stock price histories into /root/output/index.html with js/, css/, and data/ subdirectories."
---

# D3 v6 Stock Bubble Chart + Linked Table

Builds a portable, offline single-page web app from a stock-descriptions CSV
and a directory of per-stock price-history CSVs. All current-instance values
(sectors, tickers, market caps) are discovered from the supplied CSV at
runtime — nothing is hard-coded.

## Key design decisions (from public D3 domain knowledge)

- **Bubble sizing**: `d3.scaleSqrt` so circle *area* is proportional to
  market cap. ETFs (no marketCap) get a **uniform** radius, never 0/NaN.
- **Clustering**: `forceX`/`forceY` pull each node toward its sector's
  cluster center (sectors distributed across the width, shared y-center),
  plus a weak `forceCenter` to keep the whole layout centered.
- **No overlap**: `forceCollide` with radius = rendered radius + padding.
- **Labels**: `<text>` siblings of the circles, `pointer-events: none`,
  positioned on every `tick`.
- **Legend**: HTML `<div id="legend">` (not SVG) with a colored swatch +
  sector name for *every* sector present.
- **Tooltip**: absolutely-positioned `<div class="tooltip">`, shown via a
  `.visible` opacity class; **suppressed for ETFs** (no marketCap).
- **Table**: D3 data-join into `<tbody>`, columns Ticker / Full name /
  Sector / Market cap (formatted `1.64T` style). Scrollable.
- **Linking**: single `selectStock(ticker)` toggles `.selected` on both the
  matching bubble and table row; works from either view.
- **Layout**: CSS flexbox row so chart and table sit side by side.
- **Offline**: D3 v6 shipped locally at `js/d3.v6.min.js` (no CDN).

## End-to-end usage (fresh agent)

Run the builder, then the validator. Paths below are the task defaults; adapt
them if the input lives elsewhere.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-d3-bubble-stock-viz/scripts')
from build_assets import build_app
from validators import validate_output

result = build_app(
    data_csv='/root/data/stock-descriptions.csv',
    indiv_dir='/root/data/indiv-stock',
    out_dir='/root/output',
)
print(result)

ok, errors = validate_output('/root/output', '/root/data/stock-descriptions.csv')
print('VALID' if ok else 'INVALID')
for e in errors:
    print(' -', e)
assert ok, errors
```

## Serving for a browser

CSV loading is subject to same-origin policy, so serve over HTTP rather than
`file://`:

```bash
cd /root/output && python3 -m http.server 8000
# open http://localhost:8000
```

## Helper functions (scripts/build_assets.py)

- `read_stocks(csv_path)` -> list of dicts (ticker, sector, name, marketCap
  float|None, country, website). Empty marketCap -> `None`.
- `sector_order(stocks)` -> sectors in first-appearance order.
- `market_caps(stocks)` -> (min, max) of non-None market caps.
- `write_js_visualization(path, stocks, sectors)` / `write_index` /
  `write_css` / `copy_data`.
- `build_app(data_csv, indiv_dir, out_dir, d3_path=...)` -> dict of written
  paths. The single orchestration entry point.

## Validation (scripts/validators.py)

`validate_output(out_dir, data_csv)` reopens the deliverable and checks file
structure, index.html references, required D3 API usage in visualization.js,
CSS rules (tooltip/flex/selected/pointer-events), D3 v6 presence, and that the
copied CSV row count matches the source. Returns `(ok, errors)`.
