#!/usr/bin/env python3
"""End-to-end builder for a D3 v6 bubble-chart + table stock web app.

Orchestrates small helpers to produce a self-contained single-page web app:
  <out>/index.html
  <out>/js/d3.v6.min.js
  <out>/js/visualization.js
  <out>/css/style.css
  <out>/data/stock-descriptions.csv
  <out>/data/indiv-stock/*.csv

No current-instance constants are hard-coded; sectors, tickers, and values are
discovered from the supplied CSV at runtime.
"""
import csv
import json
from templates import INDEX_HTML, CSS_CONTENT, VISUALIZATION_TEMPLATE
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
D3_PATH = os.path.join(SKILL_ROOT, 'assets', 'd3.v6.min.js')


# ---------------------------------------------------------------------------
# Small, independently testable helpers
# ---------------------------------------------------------------------------
def read_stocks(csv_path):
    """Read the stock-descriptions CSV into a list of dicts.

    Returns rows with keys: ticker, sector, name, marketCap (float or None),
    country, website. marketCap is None when the field is empty (ETFs).
    """
    rows = []
    with open(csv_path, newline='') as f:
        reader = csv.DictReader(f)
        for raw in reader:
            mc_raw = (raw.get('marketCap') or '').strip()
            market_cap = float(mc_raw) if mc_raw else None
            rows.append({
                'ticker': (raw.get('ticker') or '').strip(),
                'sector': (raw.get('sector') or '').strip(),
                'name': (raw.get('full name') or '').strip(),
                'marketCap': market_cap,
                'country': (raw.get('country') or '').strip(),
                'website': (raw.get('website') or '').strip(),
            })
    return rows


def sector_order(stocks):
    """Return sectors in order of first appearance in the data."""
    seen = []
    for s in stocks:
        if s['sector'] not in seen:
            seen.append(s['sector'])
    return seen


def market_caps(stocks):
    """Return (min, max) of non-None market caps; (0,1) if none."""
    vals = [s['marketCap'] for s in stocks if s['marketCap']]
    if not vals:
        return 0.0, 1.0
    return min(vals), max(vals)



def embedded_data_json(stocks):
    """Serialize stocks to a compact JSON string for the file:// fallback."""
    import json as _json
    payload = [{
        'ticker': s['ticker'],
        'sector': s['sector'],
        'name': s['name'],
        'marketCap': s['marketCap'],
        'country': s['country'],
        'website': s['website'],
    } for s in stocks]
    return _json.dumps(payload)

def write_js_visualization(path, stocks, sectors):
    """Write js/visualization.js. Sectors/tickers are injected from runtime data."""
    mc_min, mc_max = market_caps(stocks)
    sectors_js = json.dumps(sectors)
    content = VISUALIZATION_TEMPLATE.replace('__SECTORS__', sectors_js)
    content = content.replace('__MC_MIN__', repr(mc_min)).replace('__MC_MAX__', repr(mc_max))
    with open(path, 'w') as f:
        f.write(content)


def write_index(path, embedded=None):
    html = INDEX_HTML
    if embedded is not None:
        tag = ('  <script id="stock-data" type="application/json">'
               + embedded + '</script>' + chr(10))
        html = html.replace('  <script src="js/d3.v6.min.js"></script>',
                        tag + '  <script src="js/d3.v6.min.js"></script>', 1)
    with open(path, 'w') as f:
        f.write(html)


def write_css(path):
    with open(path, 'w') as f:
        f.write(CSS_CONTENT)


def copy_data(data_dir, csv_path, indiv_dir):
    """Copy input data into the output data directory."""
    os.makedirs(os.path.join(data_dir, 'indiv-stock'), exist_ok=True)
    shutil.copy(csv_path, os.path.join(data_dir, 'stock-descriptions.csv'))
    for fn in os.listdir(indiv_dir):
        if fn.endswith('.csv'):
            shutil.copy(os.path.join(indiv_dir, fn),
                        os.path.join(data_dir, 'indiv-stock', fn))


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------
def build_app(data_csv, indiv_dir, out_dir, d3_path=D3_PATH):
    """Build the complete web app into out_dir. Returns dict of paths written."""
    stocks = read_stocks(data_csv)
    sectors = sector_order(stocks)

    os.makedirs(os.path.join(out_dir, 'js'), exist_ok=True)
    os.makedirs(os.path.join(out_dir, 'css'), exist_ok=True)
    os.makedirs(os.path.join(out_dir, 'data'), exist_ok=True)

    d3_out = os.path.join(out_dir, 'js', 'd3.v6.min.js')
    if os.path.exists(d3_path):
        shutil.copy(d3_path, d3_out)
    else:
        raise FileNotFoundError('d3 v6 library not found at %s' % d3_path)

    write_js_visualization(os.path.join(out_dir, 'js', 'visualization.js'), stocks, sectors)
    write_index(os.path.join(out_dir, 'index.html'),
              embedded_data_json(stocks))
    write_css(os.path.join(out_dir, 'css', 'style.css'))
    copy_data(os.path.join(out_dir, 'data'), data_csv, indiv_dir)

    return {
        'index': os.path.join(out_dir, 'index.html'),
        'd3': d3_out,
        'js': os.path.join(out_dir, 'js', 'visualization.js'),
        'css': os.path.join(out_dir, 'css', 'style.css'),
        'data': os.path.join(out_dir, 'data'),
        'n_stocks': len(stocks),
        'sectors': sectors,
    }


if __name__ == '__main__':
    data_csv = sys.argv[1] if len(sys.argv) > 1 else '/root/data/stock-descriptions.csv'
    indiv_dir = sys.argv[2] if len(sys.argv) > 2 else '/root/data/indiv-stock'
    out_dir = sys.argv[3] if len(sys.argv) > 3 else '/root/output'
    res = build_app(data_csv, indiv_dir, out_dir)
    print(json.dumps(res, indent=2))
