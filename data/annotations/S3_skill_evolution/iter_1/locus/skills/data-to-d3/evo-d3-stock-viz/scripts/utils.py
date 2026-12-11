"""Utility functions for building the D3.js stock visualization web app."""
import csv
import json
import os
import shutil


def parse_stocks_csv(csv_path):
    """Parse the stock descriptions CSV into a list of dicts.
    
    Handles missing marketCap (ETFs) by setting to None.
    Returns list of dicts with keys: ticker, sector, name, marketCap (float or None).
    """
    stocks = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticker = row.get('ticker', '').strip()
            sector = row.get('sector', '').strip()
            name = row.get('full name', '').strip()
            mc_raw = row.get('marketCap', '').strip()
            market_cap = float(mc_raw) if mc_raw else None
            stocks.append({
                'ticker': ticker,
                'sector': sector,
                'name': name,
                'marketCap': market_cap,
            })
    return stocks


def get_sectors(stocks):
    """Return sorted unique list of sectors from stocks."""
    return sorted(set(s['sector'] for s in stocks))


def get_etf_tickers(stocks):
    """Return list of tickers for ETFs (stocks with no marketCap)."""
    return [s['ticker'] for s in stocks if s['marketCap'] is None]


def format_market_cap(value):
    """Format a market cap value as human-readable string.
    
    e.g., 1641026945024 -> '1.64T', 5931642880 -> '5.93B'
    """
    if value is None:
        return 'N/A'
    if value >= 1e12:
        return f"{value / 1e12:.2f}T"
    elif value >= 1e9:
        return f"{value / 1e9:.2f}B"
    elif value >= 1e6:
        return f"{value / 1e6:.2f}M"
    elif value >= 1e3:
        return f"{value / 1e3:.2f}K"
    else:
        return str(value)


def build_stocks_json(stocks):
    """Build a JSON array string for embedding in the web app."""
    return json.dumps(stocks, indent=2)


def copy_data_files(input_data_dir, output_data_dir):
    """Copy all data files from input to output directory."""
    os.makedirs(output_data_dir, exist_ok=True)
    # Copy the main CSV
    main_csv = os.path.join(input_data_dir, 'stock-descriptions.csv')
    if os.path.exists(main_csv):
        shutil.copy2(main_csv, output_data_dir)
    # Copy individual stock files
    indiv_dir = os.path.join(input_data_dir, 'indiv-stock')
    if os.path.isdir(indiv_dir):
        indiv_out = os.path.join(output_data_dir, 'indiv-stock')
        os.makedirs(indiv_out, exist_ok=True)
        for fname in os.listdir(indiv_dir):
            src = os.path.join(indiv_dir, fname)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(indiv_out, fname))


def download_d3(output_js_dir, d3_url="https://d3js.org/d3.v6.min.js"):
    """Download D3.js v6 to the output directory. Returns path to saved file."""
    os.makedirs(output_js_dir, exist_ok=True)
    d3_path = os.path.join(output_js_dir, 'd3.v6.min.js')
    if os.path.exists(d3_path) and os.path.getsize(d3_path) > 1000:
        return d3_path
    try:
        import urllib.request
        urllib.request.urlretrieve(d3_url, d3_path)
    except Exception:
        # Fallback: try npm
        import subprocess
        subprocess.run(['npm', 'install', 'd3@6', '--prefix', '/tmp/d3-install'], 
                      capture_output=True, timeout=60)
        src = '/tmp/d3-install/node_modules/d3/dist/d3.min.js'
        if os.path.exists(src):
            shutil.copy2(src, d3_path)
        else:
            raise FileNotFoundError("Could not download or install D3.js v6")
    return d3_path


def build_visualization_js(stocks):
    """Generate the visualization.js content.
    
    This creates the complete D3.js visualization logic:
    - Force simulation with sector clustering
    - Bubble chart with sqrt-scaled radii
    - HTML legend
    - Data table
    - Click-to-highlight linking
    - Tooltips (suppressed for ETFs)
    """
    sectors = get_sectors(stocks)
    stocks_json = build_stocks_json(stocks)
    
    js = f'''// D3.js v6 Stock Visualization
// Data is embedded to avoid CORS issues with file:// protocol

const stocksData = {stocks_json};

// Convert marketCap strings to numbers, handle missing values
const stocks = stocksData.map(d => {{
    const mc = d.marketCap !== null && d.marketCap !== undefined && d.marketCap !== '' ? Number(d.marketCap) : null;
    return {{ ...d, marketCap: mc }};
}});

const sectors = {json.dumps(sectors)};

// === DIMENSIONS ===
const chartWidth = 700;
const chartHeight = 700;
const margin = {{ top: 30, right: 30, bottom: 30, left: 30 }};

// === COLOR SCALE ===
const color = d3.scaleOrdinal()
    .domain(sectors)
    .range(d3.schemeTableau10);

// === RADIUS SCALE (square-root for area-proportional encoding) ===
const mcapValues = stocks.filter(d => d.marketCap !== null).map(d => d.marketCap);
const rScale = d3.scaleSqrt()
    .domain([d3.min(mcapValues), d3.max(mcapValues)])
    .range([12, 55]);

const etfRadius = 15; // uniform radius for ETFs (no market cap)

function getRadius(d) {{
    return d.marketCap !== null ? rScale(d.marketCap) : etfRadius;
}}

// === CLUSTER CENTERS ===
// Distribute sector clusters across the chart
const clusterCenters = {{}};
const nSectors = sectors.length;
const cx = chartWidth / 2;
const cy = chartHeight / 2;
const clusterRadius = Math.min(chartWidth, chartHeight) * 0.3;

sectors.forEach((sector, i) => {{
    const angle = (2 * Math.PI * i) / nSectors - Math.PI / 2;
    clusterCenters[sector] = {{
        x: cx + clusterRadius * Math.cos(angle),
        y: cy + clusterRadius * Math.sin(angle)
    }};
}});

// === SVG SETUP ===
const svg = d3.select('#bubble-chart')
    .append('svg')
    .attr('width', chartWidth)
    .attr('height', chartHeight)
    .attr('viewBox', `0 0 ${{chartWidth}} ${{chartHeight}}`);

// === FORCE SIMULATION ===
const simulation = d3.forceSimulation(stocks)
    .force('x', d3.forceX(d => clusterCenters[d.sector].x).strength(0.15))
    .force('y', d3.forceY(d => clusterCenters[d.sector].y).strength(0.15))
    .force('collide', d3.forceCollide(d => getRadius(d) + 2).iterations(3))
    .force('charge', d3.forceManyBody().strength(-50));

// Initialize positions near cluster centers for faster convergence
stocks.forEach(d => {{
    d.x = clusterCenters[d.sector].x + (Math.random() - 0.5) * 50;
    d.y = clusterCenters[d.sector].y + (Math.random() - 0.5) * 50;
}});

// === RENDER BUBBLES ===
const nodeGroup = svg.append('g').attr('class', 'nodes');

const node = nodeGroup.selectAll('g')
    .data(stocks)
    .join('g')
    .attr('class', 'node')
    .style('cursor', 'pointer');

const circles = node.append('circle')
    .attr('r', d => getRadius(d))
    .attr('fill', d => color(d.sector))
    .attr('fill-opacity', 0.8)
    .attr('stroke', '#fff')
    .attr('stroke-width', 1.5);

const labels = node.append('text')
    .text(d => d.ticker)
    .attr('text-anchor', 'middle')
    .attr('dominant-baseline', 'central')
    .attr('font-size', d => {{
        const r = getRadius(d);
        return Math.max(8, Math.min(14, r * 0.5));
    }})
    .attr('font-family', 'Arial, sans-serif')
    .attr('font-weight', 'bold')
    .attr('fill', '#fff')
    .style('pointer-events', 'none');

// === TOOLTIP ===
const tooltip = d3.select('body').append('div')
    .attr('class', 'tooltip')
    .style('opacity', 0);

// === SIMULATION TICK ===
simulation.on('tick', () => {{
    node.attr('transform', d => `translate(${{d.x}},${{d.y}})`);
}});

// === EVENT HANDLERS ===
let selectedTicker = null;

function highlightBubble(ticker) {{
    circles
        .attr('stroke', d => d.ticker === ticker ? '#FFD700' : '#fff')
        .attr('stroke-width', d => d.ticker === ticker ? 3 : 1.5);
    node.attr('class', d => d.ticker === ticker ? 'node selected' : 'node');
}}

function clearBubbleHighlight() {{
    circles.attr('stroke', '#fff').attr('stroke-width', 1.5);
    node.attr('class', 'node');
}}

function highlightTableRow(ticker) {{
    d3.selectAll('#stock-table tbody tr')
        .classed('highlighted', d => d.ticker === ticker);
}}

function clearTableHighlight() {{
    d3.selectAll('#stock-table tr').classed('highlighted', false);
}}

node.on('mouseover', function(event, d) {{
    // Suppress tooltip for ETFs (no marketCap, country, or website)
    if (d.marketCap === null) return;
    
    d3.select(this).select('circle')
        .transition().duration(200)
        .attr('fill-opacity', 1)
        .attr('stroke', '#FFD700')
        .attr('stroke-width', 3);
    
    tooltip.transition().duration(200).style('opacity', 1);
    tooltip.html(
        `<strong>${{d.ticker}}</strong><br>` +
        `${{d.name}}<br>` +
        `Sector: ${{d.sector}}`
    );
}})
.on('mousemove', function(event) {{
    if (event.currentTarget.__data__.marketCap === null) return;
    tooltip
        .style('left', (event.pageX + 12) + 'px')
        .style('top', (event.pageY - 28) + 'px');
}})
.on('mouseout', function(event, d) {{
    if (d.marketCap === null) return;
    
    const isStillSelected = d.ticker === selectedTicker;
    d3.select(this).select('circle')
        .transition().duration(200)
        .attr('fill-opacity', 0.8)
        .attr('stroke', isStillSelected ? '#FFD700' : '#fff')
        .attr('stroke-width', isStillSelected ? 3 : 1.5);
    
    tooltip.transition().duration(300).style('opacity', 0);
}})
.on('click', function(event, d) {{
    if (selectedTicker === d.ticker) {{
        // Deselect
        selectedTicker = null;
        clearBubbleHighlight();
        clearTableHighlight();
    }} else {{
        selectedTicker = d.ticker;
        clearBubbleHighlight();
        highlightBubble(d.ticker);
        clearTableHighlight();
        highlightTableRow(d.ticker);
    }}
    event.stopPropagation();
}});

// Click on background to deselect
svg.on('click', () => {{
    selectedTicker = null;
    clearBubbleHighlight();
    clearTableHighlight();
}});

// === LEGEND (HTML-based) ===
const legend = d3.select('#legend');
sectors.forEach(sector => {{
    const entry = legend.append('div').attr('class', 'legend-item');
    entry.append('span')
        .attr('class', 'legend-swatch')
        .style('background-color', color(sector));
    entry.append('span')
        .attr('class', 'legend-label')
        .text(sector);
}});

// === DATA TABLE ===
function formatMarketCap(value) {{
    if (value === null || value === undefined) return 'N/A';
    if (value >= 1e12) return (value / 1e12).toFixed(2) + 'T';
    if (value >= 1e9) return (value / 1e9).toFixed(2) + 'B';
    if (value >= 1e6) return (value / 1e6).toFixed(2) + 'M';
    if (value >= 1e3) return (value / 1e3).toFixed(2) + 'K';
    return String(value);
}}

const table = d3.select('#stock-table');

// Header
const thead = table.append('thead').append('tr');
['Ticker symbol', 'Full company name', 'Sector', 'Market cap'].forEach(col => {{
    thead.append('th').text(col);
}});

// Body
const tbody = table.append('tbody');
const rows = tbody.selectAll('tr')
    .data(stocks)
    .join('tr')
    .attr('class', 'stock-row')
    .style('cursor', 'pointer');

rows.append('td').text(d => d.ticker).attr('class', 'ticker-cell');
rows.append('td').text(d => d.name).attr('class', 'name-cell');
rows.append('td').text(d => d.sector).attr('class', 'sector-cell');
rows.append('td').text(d => formatMarketCap(d.marketCap)).attr('class', 'mcap-cell');

// Table row click handler
rows.on('click', function(event, d) {{
    if (selectedTicker === d.ticker) {{
        selectedTicker = null;
        clearBubbleHighlight();
        clearTableHighlight();
    }} else {{
        selectedTicker = d.ticker;
        clearBubbleHighlight();
        highlightBubble(d.ticker);
        clearTableHighlight();
        highlightTableRow(d.ticker);
        // Scroll row into view
        d3.select(this).node().scrollIntoView({{ behavior: 'smooth', block: 'nearest' }});
    }}
    event.stopPropagation();
}});
'''
    return js


def build_html():
    """Generate index.html content."""
    return '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Stock Visualization Dashboard</title>
    <link rel="stylesheet" href="css/style.css">
</head>
<body>
    <h1>Stock Market Visualization</h1>
    <div class="container">
        <div class="chart-section">
            <h2>Bubble Chart by Sector</h2>
            <div id="bubble-chart"></div>
            <div id="legend" class="legend"></div>
        </div>
        <div class="table-section">
            <h2>Stock Details</h2>
            <div id="table-wrapper">
                <table id="stock-table"></table>
            </div>
        </div>
    </div>
    <script src="js/d3.v6.min.js"></script>
    <script src="js/visualization.js"></script>
</body>
</html>'''


def build_css():
    """Generate style.css content."""
    return '''* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: Arial, Helvetica, sans-serif;
    background-color: #f5f7fa;
    color: #333;
    padding: 20px;
}

h1 {
    text-align: center;
    margin-bottom: 20px;
    color: #2c3e50;
}

h2 {
    margin-bottom: 10px;
    color: #34495e;
}

.container {
    display: flex;
    flex-direction: row;
    gap: 20px;
    align-items: flex-start;
    max-width: 1400px;
    margin: 0 auto;
}

.chart-section {
    flex: 1;
    min-width: 400px;
    background: white;
    border-radius: 8px;
    padding: 15px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.table-section {
    flex: 1;
    min-width: 400px;
    background: white;
    border-radius: 8px;
    padding: 15px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

#bubble-chart svg {
    display: block;
    margin: 0 auto;
}

.legend {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 10px;
    padding: 10px;
    justify-content: center;
}

.legend-item {
    display: flex;
    align-items: center;
    gap: 5px;
}

.legend-swatch {
    display: inline-block;
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #ccc;
}

.legend-label {
    font-size: 13px;
}

#table-wrapper {
    max-height: 650px;
    overflow-y: auto;
    border: 1px solid #e0e0e0;
    border-radius: 4px;
}

#stock-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

#stock-table thead {
    position: sticky;
    top: 0;
    z-index: 1;
}

#stock-table th {
    background-color: #2c3e50;
    color: white;
    padding: 10px 8px;
    text-align: left;
    font-weight: 600;
}

#stock-table td {
    padding: 8px;
    border-bottom: 1px solid #eee;
}

#stock-table tbody tr {
    transition: background-color 0.2s;
}

#stock-table tbody tr:hover {
    background-color: #ecf0f1;
}

#stock-table tbody tr.highlighted {
    background-color: #FFF3CD !important;
    border-left: 3px solid #FFD700;
}

.tooltip {
    position: absolute;
    pointer-events: none;
    background-color: rgba(0, 0, 0, 0.85);
    color: white;
    padding: 8px 12px;
    border-radius: 4px;
    font-size: 13px;
    line-height: 1.5;
    opacity: 0;
    transition: opacity 0.2s;
    z-index: 1000;
    max-width: 300px;
}

.node.selected circle {
    stroke: #FFD700 !important;
    stroke-width: 3 !important;
}
'''


def build_web_app(input_data_dir, output_dir, d3_source_path=None):
    """End-to-end builder: creates the complete web app in output_dir.
    
    Args:
        input_data_dir: Path to input data (containing stock-descriptions.csv and indiv-stock/)
        output_dir: Path to output directory (will create subdirs)
        d3_source_path: Optional path to a local D3.js v6 file. If None, downloads it.
    
    Returns:
        dict with paths to all created files
    """
    # Create output directories
    os.makedirs(os.path.join(output_dir, 'js'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'css'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'data'), exist_ok=True)
    
    # Parse input data
    stocks_csv = os.path.join(input_data_dir, 'stock-descriptions.csv')
    stocks = parse_stocks_csv(stocks_csv)
    
    # Copy data files
    copy_data_files(input_data_dir, os.path.join(output_dir, 'data'))
    
    # Get D3.js
    if d3_source_path and os.path.exists(d3_source_path):
        d3_dest = os.path.join(output_dir, 'js', 'd3.v6.min.js')
        shutil.copy2(d3_source_path, d3_dest)
    else:
        download_d3(os.path.join(output_dir, 'js'))
    
    # Generate visualization.js
    viz_js = build_visualization_js(stocks)
    with open(os.path.join(output_dir, 'js', 'visualization.js'), 'w') as f:
        f.write(viz_js)
    
    # Generate index.html
    with open(os.path.join(output_dir, 'index.html'), 'w') as f:
        f.write(build_html())
    
    # Generate style.css
    with open(os.path.join(output_dir, 'css', 'style.css'), 'w') as f:
        f.write(build_css())
    
    return {
        'html': os.path.join(output_dir, 'index.html'),
        'js_d3': os.path.join(output_dir, 'js', 'd3.v6.min.js'),
        'js_viz': os.path.join(output_dir, 'js', 'visualization.js'),
        'css': os.path.join(output_dir, 'css', 'style.css'),
        'data': os.path.join(output_dir, 'data'),
    }


def validate_output(output_dir):
    """Validate that all required output files exist and have expected content.
    
    Returns list of error strings (empty if valid).
    """
    errors = []
    
    required_files = [
        os.path.join(output_dir, 'index.html'),
        os.path.join(output_dir, 'js', 'd3.v6.min.js'),
        os.path.join(output_dir, 'js', 'visualization.js'),
        os.path.join(output_dir, 'css', 'style.css'),
    ]
    
    for f in required_files:
        if not os.path.exists(f):
            errors.append(f"Missing file: {f}")
    
    # Check data directory
    data_dir = os.path.join(output_dir, 'data')
    if not os.path.isdir(data_dir):
        errors.append("Missing data directory")
    else:
        if not os.path.exists(os.path.join(data_dir, 'stock-descriptions.csv')):
            errors.append("Missing data/stock-descriptions.csv")
        if not os.path.isdir(os.path.join(data_dir, 'indiv-stock')):
            errors.append("Missing data/indiv-stock/")
    
    # Check index.html references
    html_path = os.path.join(output_dir, 'index.html')
    if os.path.exists(html_path):
        with open(html_path) as f:
            html = f.read()
        if 'js/d3.v6.min.js' not in html:
            errors.append("index.html does not reference js/d3.v6.min.js")
        if 'js/visualization.js' not in html:
            errors.append("index.html does not reference js/visualization.js")
        if 'css/style.css' not in html:
            errors.append("index.html does not reference css/style.css")
    
    # Check visualization.js content
    viz_path = os.path.join(output_dir, 'js', 'visualization.js')
    if os.path.exists(viz_path):
        with open(viz_path) as f:
            viz = f.read()
        required_patterns = [
            'd3.forceSimulation',
            'd3.forceX',
            'd3.forceY',
            'd3.forceCollide',
            'd3.scaleSqrt',
            'd3.scaleOrdinal',
            'tooltip',
            'highlighted',
            'formatMarketCap',
        ]
        for pattern in required_patterns:
            if pattern not in viz:
                errors.append(f"visualization.js missing pattern: {pattern}")
    
    # Check D3 file is reasonable size
    d3_path = os.path.join(output_dir, 'js', 'd3.v6.min.js')
    if os.path.exists(d3_path):
        size = os.path.getsize(d3_path)
        if size < 10000:
            errors.append(f"D3.js file too small ({size} bytes), may be corrupted")
    
    return errors
