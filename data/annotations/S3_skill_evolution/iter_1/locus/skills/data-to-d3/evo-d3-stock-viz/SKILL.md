---
name: evo-d3-stock-viz
description: "Build a D3.js v6 single-page web app visualizing stock data with a force-simulated bubble chart (sector clusters, sqrt-scaled radii, HTML legend, tooltips, click-to-highlight) and a linked data table. Use when tasked with creating an interactive D3 stock visualization from CSV input data."
---

# D3.js Stock Visualization Builder

Builds a complete single-page web app with:
- **Bubble chart**: Force simulation with sector clustering via forceX/forceY, sqrt-scaled radii by market cap, uniform radius for ETFs, forceCollide to prevent overlap, ticker labels inside bubbles, HTML legend, tooltips (suppressed for ETFs)
- **Data table**: All 50 stocks with ticker, name, sector, and formatted market cap
- **View linking**: Click bubble highlights table row and vice versa
- **Self-contained**: D3.js v6 loaded locally, data embedded as JSON (avoids CORS with file://)

## End-to-End Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-d3-stock-viz/scripts')
from utils import build_web_app, validate_output

# Build the complete web app
result = build_web_app(
    input_data_dir='/root/data',
    output_dir='/root/output'
)
print("Built files:")
for k, v in result.items():
    print(f"  {k}: {v}")

# Validate the output
errors = validate_output('/root/output')
if errors:
    print("VALIDATION ERRORS:")
    for e in errors:
        print(f"  - {e}")
else:
    print("All validations passed!")
```

## Key Design Decisions

1. **Data embedding**: Stock data is embedded as JSON in visualization.js to avoid CORS issues when opened via file:// protocol. Individual stock price CSVs are copied to data/ for reference.

2. **Square-root scale for bubble sizing**: `d3.scaleSqrt()` maps market cap to radius so that bubble *area* is proportional to market cap. ETFs (no marketCap) get a uniform default radius.

3. **Sector clustering**: Each sector gets a target position distributed on a circle. `forceX`/`forceY` pull each node toward its sector's center with moderate strength (0.15). `forceCollide` prevents overlap. `forceManyBody` with small negative strength provides mild repulsion.

4. **HTML legend**: Built as `<div>` elements (not SVG) for accessibility and DOM compatibility. Each entry has a colored swatch and sector name.

5. **Tooltip suppression for ETFs**: The mouseover handler checks if marketCap is null and returns early, preventing tooltip display for ETF entries.

6. **Click-to-highlight linking**: A shared `selectedTicker` state variable. Clicking a bubble highlights the matching table row (CSS class `highlighted`). Clicking a table row highlights the matching bubble (gold stroke). Clicking the same element again deselects.

7. **Market cap formatting**: Custom function using financial suffixes (T, B, M, K) with 2 decimal places. Returns "N/A" for missing values.

## File Structure

```
output/
├── index.html          # Entry point, loads CSS and JS
├── css/style.css       # Layout (flexbox side-by-side), tooltip, table, highlight styles
├── js/d3.v6.min.js     # D3.js v6 library (local, no CDN)
├── js/visualization.js # All visualization logic
└── data/               # Copied input data
    ├── stock-descriptions.csv
    └── indiv-stock/    # Individual stock price histories
```

## Utility Functions (scripts/utils.py)

- `parse_stocks_csv(csv_path)` - list of dicts with ticker, sector, name, marketCap
- `get_sectors(stocks)` - sorted unique sector list
- `get_etf_tickers(stocks)` - tickers with no marketCap
- `format_market_cap(value)` - human-readable string (e.g., "1.64T")
- `build_stocks_json(stocks)` - JSON array string
- `copy_data_files(input_dir, output_dir)` - copies CSVs and indiv-stock/
- `download_d3(output_js_dir)` - downloads D3.js v6 locally
- `build_visualization_js(stocks)` - complete visualization.js content
- `build_html()` - index.html content
- `build_css()` - style.css content
- `build_web_app(input_data_dir, output_dir, d3_source_path=None)` - end-to-end builder
- `validate_output(output_dir)` - list of validation errors (empty = valid)
