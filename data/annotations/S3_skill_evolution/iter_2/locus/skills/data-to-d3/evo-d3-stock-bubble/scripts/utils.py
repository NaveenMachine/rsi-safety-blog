"""Utility functions for building a D3 v6 stock bubble-chart + table web app.

All functions are independent and testable. The end-to-end entry point is
`build_output`; the validator is `validate_output`.
"""
import csv
import os
import re
import shutil
import subprocess
import sys

D3_URLS = [
    "https://cdn.jsdelivr.net/npm/d3@6.7.0/dist/d3.min.js",
    "https://unpkg.com/d3@6.7.0/dist/d3.min.js",
    "https://d3js.org/d3.v6.min.js",
]


def parse_stocks(csv_path):
    """Parse stock-descriptions.csv into a list of dicts.

    Each record: {ticker, sector, name, marketCap(float or None)}.
    marketCap is None when the field is empty (e.g. ETFs).
    """
    stocks = []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticker = (row.get("ticker") or "").strip()
            if not ticker:
                continue
            sector = (row.get("sector") or "").strip()
            name = (row.get("full name") or "").strip()
            mc_raw = (row.get("marketCap") or "").strip()
            mc = float(mc_raw) if mc_raw else None
            stocks.append({"ticker": ticker, "sector": sector, "name": name, "marketCap": mc})
    return stocks


def format_market_cap(value):
    """Format a market-cap number as a human-readable financial suffix.

    1641026945024 -> '1.64T'; 5931642880 -> '5.93B'; None -> '-'.
    Uses 2 decimal places and strips trailing zeros.
    """
    if value is None:
        return "-"
    v = float(value)
    if v >= 1e12:
        num, suffix = v / 1e12, "T"
    elif v >= 1e9:
        num, suffix = v / 1e9, "B"
    elif v >= 1e6:
        num, suffix = v / 1e6, "M"
    elif v >= 1e3:
        num, suffix = v / 1e3, "K"
    else:
        num, suffix = v, ""
    s = "%.2f" % num
    s = s.rstrip("0").rstrip(".")
    return s + suffix


def get_sectors(stocks):
    """Return sorted list of distinct sector names present in data."""
    return sorted(set(s["sector"] for s in stocks if s["sector"]))


def generate_visualization_js(embedded_data=None):
    """Return the full source of js/visualization.js (D3 v6 app logic).

    If embedded_data (a list of {ticker,sector,name,marketCap} dicts) is provided,
    it is serialized into the EMBEDDED_DATA constant as an offline fallback.
    """
    import json as _json
    _emb = _json.dumps(embedded_data) if embedded_data is not None else "[]"
    _tpl = r"""
(function () {
  "use strict";

  var EMBEDDED_DATA = __EMBEDDED_DATA__;

  var width = 760, height = 620;
  var minR = 14, maxR = 64;
  var etfR = 18;          // uniform radius for ETFs (no market cap)
  var pad = 2;            // collision padding

  var tooltip = d3.select("body").append("div")
    .attr("class", "tooltip")
    .style("opacity", 0);

  var svg = d3.select("#bubble-chart").append("svg")
    .attr("width", width).attr("height", height);

  var nodes = [];
  var sim = null;
  var selectedTicker = null;
  var rowByTicker = {};

  function radiusOf(d) {
    return (d.marketCap == null) ? etfR : rScale(d.marketCap);
  }

  function isETF(d) {
    return d.marketCap == null;
  }

  var rScale = d3.scaleSqrt().range([minR, maxR]);

  function buildTable(data) {
    var tbody = d3.select("#stock-table tbody");
    var rows = tbody.selectAll("tr")
      .data(data, function (d) { return d.ticker; })
      .join("tr")
      .attr("data-ticker", function (d) { return d.ticker; })
      .style("cursor", "pointer");

    rows.selectAll("td")
      .data(function (d) {
        return [d.ticker, d.name, d.sector, formatCap(d.marketCap)];
      })
      .join("td")
      .text(function (v) { return v; });

    rows.on("click", function (event, d) {
      selectStock(d.ticker);
    });

    data.forEach(function (d) { rowByTicker[d.ticker] = d3.select("tr[data-ticker='" + d.ticker + "']"); });
  }

  function formatCap(v) {
    if (v == null) return "-";
    var x = Number(v);
    if (x >= 1e12) return trim(x / 1e12) + "T";
    if (x >= 1e9)  return trim(x / 1e9) + "B";
    if (x >= 1e6)  return trim(x / 1e6) + "M";
    if (x >= 1e3)  return trim(x / 1e3) + "K";
    return String(x);
  }
  function trim(n) {
    var s = n.toFixed(2);
    return s.replace(/\.?0+$/, "");
  }

  function selectStock(ticker) {
    if (selectedTicker === ticker) {
      clearSelection();
      return;
    }
    clearSelection();
    selectedTicker = ticker;
    d3.selectAll("circle.bubble").filter(function (d) { return d.ticker === ticker; })
      .classed("selected", true);
    if (rowByTicker[ticker]) rowByTicker[ticker].classed("selected", true);
  }

  function clearSelection() {
    selectedTicker = null;
    d3.selectAll("circle.bubble").classed("selected", false);
    d3.selectAll("#stock-table tbody tr").classed("selected", false);
  }

  function buildLegend(sectors, color) {
    var legend = d3.select("#legend");
    legend.selectAll("div.legend-item")
      .data(sectors)
      .join("div")
      .attr("class", "legend-item")
      .each(function (s) {
        var item = d3.select(this);
        item.append("span").attr("class", "legend-swatch")
          .style("background-color", color(s));
        item.append("span").attr("class", "legend-label").text(s);
      });
  }

  function render(data) {
    var mcVals = data.filter(function (d) { return d.marketCap != null; })
      .map(function (d) { return d.marketCap; });
    rScale.domain([Math.min.apply(null, mcVals), Math.max.apply(null, mcVals)]);

    var sectors = Array.from(new Set(data.map(function (d) { return d.sector; }))).sort();
    var color = d3.scaleOrdinal().domain(sectors).range(d3.schemeTableau10);

    buildLegend(sectors, color);
    buildTable(data);

    // cluster centers: spread sectors around the center of the chart
    var cx = width / 2, cy = height / 2;
    var n = sectors.length;
    var cluster = {};
    sectors.forEach(function (s, i) {
      var ang = (2 * Math.PI * i) / n - Math.PI / 2;
      var rad = 175;
      cluster[s] = { x: cx + rad * Math.cos(ang), y: cy + rad * Math.sin(ang) };
    });

    nodes = data.map(function (d) {
      var c = cluster[d.sector] || { x: cx, y: cy };
      return Object.assign({}, d, { x: c.x + (Math.random() - 0.5) * 20, y: c.y + (Math.random() - 0.5) * 20 });
    });

    var g = svg.append("g");

    var node = g.selectAll("g.node")
      .data(nodes, function (d) { return d.ticker; })
      .join("g")
      .attr("class", "node")
      .style("cursor", "pointer");

    var circles = node.append("circle")
      .attr("class", "bubble")
      .attr("r", function (d) { return radiusOf(d); })
      .attr("fill", function (d) { return color(d.sector); })
      .attr("stroke", "#fff")
      .attr("stroke-width", 1.5)
      .attr("fill-opacity", 0.85);

    var labels = node.append("text")
      .text(function (d) { return d.ticker; })
      .attr("text-anchor", "middle")
      .attr("dominant-baseline", "central")
      .attr("font-size", function (d) { return Math.max(8, radiusOf(d) * 0.55) + "px"; })
      .attr("font-weight", "bold")
      .attr("fill", "#fff")
      .style("pointer-events", "none");

    sim = d3.forceSimulation(nodes)
      .force("x", d3.forceX(function (d) { return (cluster[d.sector] || { x: cx }).x; }).strength(0.12))
      .force("y", d3.forceY(function (d) { return (cluster[d.sector] || { y: cy }).y; }).strength(0.12))
      .force("collide", d3.forceCollide(function (d) { return radiusOf(d) + pad; }))
      .force("charge", d3.forceManyBody().strength(-40))
      .on("tick", function () {
        node.attr("transform", function (d) {
          d.x = Math.max(radiusOf(d), Math.min(width - radiusOf(d), d.x));
          d.y = Math.max(radiusOf(d), Math.min(height - radiusOf(d), d.y));
          return "translate(" + d.x + "," + d.y + ")";
        });
      });

    node.on("mouseover", function (event, d) {
        if (isETF(d)) return;   // no tooltip for ETFs
        tooltip.style("opacity", 1)
          .html("<b>" + d.ticker + "</b><br/>" + d.name + "<br/>Sector: " + d.sector);
      })
      .on("mousemove", function (event, d) {
        if (isETF(d)) return;
        tooltip.style("left", (event.pageX + 12) + "px")
          .style("top", (event.pageY - 20) + "px");
      })
      .on("mouseout", function (event, d) {
        if (isETF(d)) return;
        tooltip.style("opacity", 0);
      })
      .on("click", function (event, d) {
        selectStock(d.ticker);
      });
  }

  function toNum(v) { return (v === "" || v == null) ? null : Number(v); }

  function rowsToData(rows) {
    return rows.map(function (r) {
      return {
        ticker: r.ticker,
        sector: r.sector,
        name: r["full name"],
        marketCap: toNum(r.marketCap)
      };
    }).filter(function (d) { return d.ticker; });
  }

  function loadSync() {
    var xhr = new XMLHttpRequest();
    xhr.open("GET", "data/stock-descriptions.csv", false);
    xhr.send();
    if (xhr.status === 200 || xhr.status === 0) {
      return d3.csvParse(xhr.responseText);
    }
    return null;
  }

  function boot() {
    d3.csv("data/stock-descriptions.csv").then(function (rows) {
      render(rowsToData(rows));
    }).catch(function (err) {
      // Fallback 1: synchronous XHR (works when fetch is blocked, e.g. some file:// setups)
      try {
        var rows = loadSync();
        if (rows && rows.length) { render(rowsToData(rows)); return; }
      } catch (e) { /* ignore */ }
      // Fallback 2: embedded data baked in at build time (works fully offline / file://)
      if (EMBEDDED_DATA && EMBEDDED_DATA.length) { render(EMBEDDED_DATA); return; }
      console.error("Failed to load data:", err);
    });
  }
  boot();
})();
"""
    return _tpl.replace("__EMBEDDED_DATA__", _emb)


def generate_css():
    """Return css/style.css content: side-by-side layout, tooltip, highlight, table, legend."""
    return """
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: #f5f6fa;
  color: #222;
}
h1 { margin: 18px 24px 6px; font-size: 22px; }
.subtitle { margin: 0 24px 12px; color: #666; font-size: 13px; }

/* Side-by-side horizontal arrangement */
.container {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
  gap: 20px;
  padding: 0 24px 24px;
}
.chart-panel {
  flex: 0 0 auto;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.12);
  padding: 12px;
}
.table-panel {
  flex: 1 1 auto;
  min-width: 320px;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.12);
  padding: 12px;
  display: flex;
  flex-direction: column;
}
#bubble-chart svg { display: block; margin: 0 auto; }

/* Legend (HTML) */
#legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  padding: 6px 4px 10px;
  border-bottom: 1px solid #eee;
  margin-bottom: 8px;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.legend-swatch {
  width: 14px;
  height: 14px;
  border-radius: 3px;
  display: inline-block;
  border: 1px solid rgba(0,0,0,0.15);
}
.legend-label { color: #333; }

/* Table */
#stock-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  max-height: 560px;
  overflow-y: auto;
}
#stock-table thead th {
  position: sticky;
  top: 0;
  background: #2c3e50;
  color: #fff;
  text-align: left;
  padding: 8px 10px;
}
#stock-table tbody td {
  padding: 7px 10px;
  border-bottom: 1px solid #eee;
}
#stock-table tbody tr { cursor: pointer; }
#stock-table tbody tr:hover { background: #eef4fb; }

/* Highlight / selected state (chart + table) */
tr.selected { background: #fff3b0 !important; }
circle.selected { stroke: #e67e22 !important; stroke-width: 4 !important; }

/* Tooltip */
.tooltip {
  position: absolute;
  pointer-events: none;
  background: rgba(20, 20, 20, 0.92);
  color: #fff;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.5;
  opacity: 0;
  transition: opacity 0.15s ease;
  z-index: 10;
  max-width: 260px;
}
"""


def generate_index_html():
    """Return index.html content for the single-page web app."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Stock Bubble Chart &amp; Table</title>
  <link rel="stylesheet" href="css/style.css" />
</head>
<body>
  <h1>Company Stock Visualization</h1>
  <p class="subtitle">Bubble chart (sized by market cap, clustered by sector) and stock table. Click a bubble or a row to highlight both.</p>
  <div class="container">
    <div class="chart-panel">
      <div id="legend"></div>
      <div id="bubble-chart"></div>
    </div>
    <div class="table-panel">
      <table id="stock-table">
        <thead>
          <tr>
            <th>Ticker symbol</th>
            <th>Full company name</th>
            <th>Sector</th>
            <th>Market cap</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>
  <script src="js/d3.v6.min.js"></script>
  <script src="js/visualization.js"></script>
</body>
</html>
"""


def fetch_d3(dest_path):
    """Download D3 v6 minified build to dest_path. Tries multiple CDNs.

    If a valid file already exists at dest_path, it is left untouched.
    """
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 10000:
        return dest_path
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    for url in D3_URLS:
        try:
            out = subprocess.run(
                ["curl", "-sL", "--max-time", "40", url, "-o", dest_path],
                capture_output=True, timeout=60,
            )
            if out.returncode == 0 and os.path.exists(dest_path) and os.path.getsize(dest_path) > 10000:
                with open(dest_path) as f:
                    head = f.read(400)
                if "d3" in head.lower():
                    return dest_path
        except Exception:
            continue
    raise RuntimeError("Could not download D3 v6 from any known CDN")


def copy_data(data_dir, output_data_dir):
    """Copy the input data directory into output_data_dir.

    - copies stock-descriptions.csv
    - copies every file in indiv-stock/ (matched case-insensitively to the
      stock tickers, but in practice all files are copied as-is)
    """
    os.makedirs(output_data_dir, exist_ok=True)
    csv_src = os.path.join(data_dir, "stock-descriptions.csv")
    if os.path.exists(csv_src):
        shutil.copy2(csv_src, os.path.join(output_data_dir, "stock-descriptions.csv"))
    indiv_src = os.path.join(data_dir, "indiv-stock")
    if os.path.isdir(indiv_src):
        indiv_dst = os.path.join(output_data_dir, "indiv-stock")
        os.makedirs(indiv_dst, exist_ok=True)
        for fn in os.listdir(indiv_src):
            src = os.path.join(indiv_src, fn)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(indiv_dst, fn))
    return output_data_dir


def build_output(data_dir, output_dir):
    """End-to-end entry point: produce the complete web app under output_dir.

    Creates:
      output_dir/index.html
      output_dir/js/d3.v6.min.js
      output_dir/js/visualization.js
      output_dir/css/style.css
      output_dir/data/...  (copied input data)
    Returns a dict of the produced paths.
    """
    os.makedirs(os.path.join(output_dir, "js"), exist_ok=True)
    os.makedirs(os.path.join(output_dir, "css"), exist_ok=True)
    os.makedirs(os.path.join(output_dir, "data"), exist_ok=True)

    with open(os.path.join(output_dir, "index.html"), "w") as f:
        f.write(generate_index_html())
    csv_src = os.path.join(data_dir, "stock-descriptions.csv")
    embedded = parse_stocks(csv_src) if os.path.exists(csv_src) else None
    with open(os.path.join(output_dir, "js", "visualization.js"), "w") as f:
        f.write(generate_visualization_js(embedded))
    with open(os.path.join(output_dir, "css", "style.css"), "w") as f:
        f.write(generate_css())
    d3_path = fetch_d3(os.path.join(output_dir, "js", "d3.v6.min.js"))
    copy_data(data_dir, os.path.join(output_dir, "data"))

    return {
        "index": os.path.join(output_dir, "index.html"),
        "d3": d3_path,
        "js": os.path.join(output_dir, "js", "visualization.js"),
        "css": os.path.join(output_dir, "css", "style.css"),
        "data": os.path.join(output_dir, "data"),
    }


def validate_output(output_dir, data_dir=None):
    """Reopen the produced web app and verify instruction-level invariants.

    Returns (ok: bool, messages: list[str]). Fails closed on any missing
    required element.
    """
    msgs = []
    ok = True

    def check(cond, label):
        nonlocal ok
        if cond:
            msgs.append("OK   " + label)
        else:
            msgs.append("FAIL " + label)
            ok = False

    idx = os.path.join(output_dir, "index.html")
    js = os.path.join(output_dir, "js", "visualization.js")
    d3 = os.path.join(output_dir, "js", "d3.v6.min.js")
    css = os.path.join(output_dir, "css", "style.css")
    data = os.path.join(output_dir, "data")

    for p, label in [
        (idx, "index.html exists"),
        (js, "js/visualization.js exists"),
        (d3, "js/d3.v6.min.js exists"),
        (css, "css/style.css exists"),
        (data, "data/ directory exists"),
    ]:
        check(os.path.exists(p), label)
    if not ok:
        return ok, msgs

    html = open(idx).read()
    check("css/style.css" in html, "index.html links css/style.css")
    check("js/d3.v6.min.js" in html, "index.html loads js/d3.v6.min.js")
    check("js/visualization.js" in html, "index.html loads js/visualization.js")
    check(html.index("js/d3.v6.min.js") < html.index("js/visualization.js"),
          "d3 loaded before visualization.js")
    check('id="bubble-chart"' in html, "index.html has #bubble-chart container")
    check('id="stock-table"' in html, "index.html has #stock-table container")
    for col in ["Ticker symbol", "Full company name", "Sector", "Market cap"]:
        check(col in html, "table header column: " + col)

    d3src = open(d3).read()
    check(len(d3src) > 10000, "d3.v6.min.js is a real library file")

    vjs = open(js).read()
    check("scaleSqrt" in vjs, "uses square-root scale for bubble sizing")
    check("forceX" in vjs and "forceY" in vjs, "uses forceX/forceY for sector clustering")
    check("forceCollide" in vjs, "uses forceCollide to prevent overlap")
    check("forceSimulation" in vjs, "uses a D3 force simulation")
    check("isETF" in vjs or "marketCap == null" in vjs, "suppresses tooltip for ETFs")
    check("mouseover" in vjs and "mouseout" in vjs, "has hover tooltip handlers")
    check("selectStock" in vjs, "has click-to-highlight linking logic")
    check("data-ticker" in vjs, "table rows keyed by ticker for linking")
    check("#legend" in vjs, "builds an HTML legend")
    check("schemeTableau10" in vjs or "scaleOrdinal" in vjs, "categorical color scale")

    c = open(css).read()
    check("display: flex" in c and "flex-direction: row" in c, "side-by-side flexbox layout")
    check(".selected" in c, "has a selected/highlight class")
    check(".tooltip" in c, "has tooltip styling")
    check("overflow-y: auto" in c, "table is scrollable")

    if data_dir is not None:
        check(os.path.exists(os.path.join(data, "stock-descriptions.csv")),
              "data/stock-descriptions.csv copied")
        check(os.path.isdir(os.path.join(data, "indiv-stock")),
              "data/indiv-stock/ copied")
        n_indiv = len([f for f in os.listdir(os.path.join(data, "indiv-stock"))
                       if f.endswith(".csv")]) if os.path.isdir(os.path.join(data, "indiv-stock")) else 0
        check(n_indiv > 0, "indiv-stock CSVs copied (" + str(n_indiv) + ")")

    return ok, msgs
