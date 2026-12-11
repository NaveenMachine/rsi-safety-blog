---
name: evo-d3-bubble-chart
description: "Build a D3.js v6 single-page web app with a sector-clustered bubble chart (force simulation) and a linked data table for stock visualization. Use when tasked with creating interactive stock visualizations using D3 force layouts, bubble charts, and coordinated table views."
---

# D3.js v6 Bubble Chart + Table Web App

Builds a self-contained single-page web app that visualizes stock data with:
- A force-directed bubble chart clustered by sector (forceX/forceY + forceCollide)
- A data table with formatted market cap values
- Click-to-highlight linking between bubbles and table rows
- Hover tooltips (suppressed for ETFs without marketCap)
- HTML legend for sector colors

## Key Domain Rules

1. **Bubble sizing**: Use `d3.scaleSqrt()` (square-root scale) so area is proportional to market cap. ETFs (no marketCap) get a uniform fixed radius (25px).
2. **Clustering**: Assign each sector a target (x, y) center. Use `d3.forceX`/`d3.forceY` with per-node target accessors to pull bubbles toward their sector center. Use `d3.forceCollide` with radius + padding to prevent overlap.
3. **Pre-tick**: Run the simulation for ~300 ticks before first render to get a stable layout immediately.
4. **Labels**: Ticker text as sibling `<text>` elements inside a `<g>` group with the circle. Set `pointer-events: none` on text so hover reaches the circle. Update positions on every tick.
5. **Tooltips**: Show ticker, name, sector on hover. Skip tooltip entirely for ETFs (no marketCap/country/website).
6. **Table**: 4 columns: Ticker symbol, Full company name, Sector, Market cap. Format market cap as human-readable (e.g., "1.64T", "58.3B", "45.5K"). ETFs show "-".
7. **Linking**: Click bubble highlights matching table row (and vice versa). Use a single selectedTicker state variable. Toggle with `.selected` CSS class.
8. **Layout**: Flexbox row for side-by-side chart and table. Table is scrollable with sticky header.
9. **Offline**: D3 loaded from local `js/d3.v6.min.js`, not CDN.

## Build & Validate

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-d3-bubble-chart/scripts')
from build import build_output, validate_output

# Build the web app
build_output(
    input_data_dir='/root/data',
    output_dir='/root/output',
    d3_js_path='/tmp/d3.v6.min.js'  # or wherever d3.v6.min.js is
)

# Validate all files exist
validate_output('/root/output')
```

## File Structure

```
output/
├── index.html          # Entry point, loads CSS/JS, has DOM containers
├── js/
│   ├── d3.v6.min.js    # D3 library (local, offline)
│   └── visualization.js # All visualization logic
├── css/
│   └── style.css       # Layout, tooltip, table, highlight styles
└── data/
    ├── stock-descriptions.csv  # Copied from input
    └── indiv-stock/            # Copied from input
```

## Testing

Serve the output directory with a local HTTP server and open in a browser:
```bash
cd /root/output && python3 -m http.server 8080 &
# Open http://localhost:8080
```

For headless testing with playwright:
```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto('http://localhost:8080')
    page.wait_for_timeout(2000)
    # Check elements exist
    assert page.locator('#bubble-chart svg').count() == 1
    assert page.locator('.bubble-group').count() == 50
    assert page.locator('#stock-table tbody tr').count() == 50
    browser.close()
```
