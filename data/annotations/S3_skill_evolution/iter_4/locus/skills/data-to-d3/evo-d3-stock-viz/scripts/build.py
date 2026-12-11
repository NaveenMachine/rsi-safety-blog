"""End-to-end builder + validator for the D3 v6 stock visualization web app.

build_app(src_csv, indiv_dir, out_dir)  -> writes the full deliverable.
validate_app(out_dir)                   -> reopens the deliverable, checks invariants.

No current-instance constants: everything is derived from the supplied inputs.
"""
import os
import sys
import shutil
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import utils


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Stock Market Visualization</title>
<link rel="stylesheet" href="css/style.css">
</head>
<body>
<header class="app-header">
  <h1>Stock Market Bubble Chart &amp; Table</h1>
</header>
<main class="layout">
  <section class="chart-panel">
    <div id="chart" class="chart"></div>
    <div id="legend" class="legend"></div>
  </section>
  <section class="table-panel">
    <div id="table" class="table-wrap"></div>
  </section>
</main>
<div id="tooltip" class="tooltip"></div>
<script src="js/d3.v6.min.js"></script>
<script src="js/data.js"></script>
<script src="js/visualization.js"></script>
</body>
</html>
"""

STYLE_CSS = """
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: #1a1a1a;
  background: #f5f6f8;
}
.app-header {
  padding: 14px 20px;
  background: #ffffff;
  border-bottom: 1px solid #e0e0e0;
}
.app-header h1 { margin: 0; font-size: 20px; }
.layout {
  display: flex;
  flex-direction: row;
  align-items: flex-start;
  gap: 16px;
  padding: 16px;
}
.chart-panel {
  flex: 1 1 60%;
  min-width: 0;
  background: #ffffff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 8px;
}
.table-panel {
  flex: 1 1 40%;
  min-width: 0;
  background: #ffffff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 8px;
}
.chart svg { display: block; }
.bubble { cursor: pointer; stroke: #ffffff; stroke-width: 1.5px; }
.bubble.selected { stroke: #111; stroke-width: 3px; }
.bubble-label {
  pointer-events: none;
  text-anchor: middle;
  dominant-baseline: central;
  fill: #ffffff;
  font-weight: 600;
  user-select: none;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: 8px 4px 2px 4px;
}
.legend-item { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.legend-swatch { width: 14px; height: 14px; border-radius: 3px; display: inline-block; }
.table-wrap { max-height: 640px; overflow-y: auto; }
table.stock-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
table.stock-table th,
table.stock-table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid #eee;
  white-space: nowrap;
}
table.stock-table th { position: sticky; top: 0; background: #fafafa; }
table.stock-table tbody tr { cursor: pointer; }
table.stock-table tbody tr:hover { background: #f0f5ff; }
table.stock-table tbody tr.selected { background: #ffe08a; }
.tooltip {
  position: absolute;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.15s ease;
  background: rgba(20, 20, 20, 0.92);
  color: #fff;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.4;
  max-width: 260px;
  z-index: 100;
}
.tooltip.visible { opacity: 1; }
.tooltip .tt-ticker { font-weight: 700; font-size: 13px; }
"""

VISUALIZATION_JS = r"""
(function () {
  "use strict";

  var WIDTH = 760;
  var HEIGHT = 640;
  var MARGIN = { top: 20, right: 20, bottom: 20, left: 20 };
  var INNER_W = WIDTH - MARGIN.left - MARGIN.right;
  var INNER_H = HEIGHT - MARGIN.top - MARGIN.bottom;

  var MIN_R = 10;
  var MAX_R = 55;
  var ETF_R = 14;          // uniform radius for ETFs (no market cap)
  var LABEL_MIN_R = 9;     // below this we shrink font but still show

  var colorPalette = [
    "#4477aa", "#ee6677", "#228833", "#ccbb44", "#66ccee",
    "#aa3377", "#bbbbbb", "#44aa99", "#999933", "#ee8866"
  ];

  function formatMarketCap(v) {
    if (v === null || v === undefined || isNaN(v)) return "-";
    var n = Math.abs(v);
    function pick(num, suffix) {
      if (num >= 100) return num.toFixed(0) + suffix;
      if (num >= 10) return num.toFixed(1) + suffix;
      return num.toFixed(2) + suffix;
    }
    if (n >= 1e12) return pick(n / 1e12, "T");
    if (n >= 1e9) return pick(n / 1e9, "B");
    if (n >= 1e6) return pick(n / 1e6, "M");
    if (n >= 1e3) return pick(n / 1e3, "K");
    return n.toFixed(0);
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function hasTooltipData(d) {
    return !d.is_etf && d.marketCap != null &&
           d.name != null && d.name.length > 0 &&
           d.sector != null && d.sector.length > 0;
  }

  var selectedTicker = null;
  var circleByTicker = {};
  var rowByTicker = {};

  function applyHighlight() {
    d3.selectAll("circle.bubble").classed("selected", function (d) {
      return d.ticker === selectedTicker;
    });
    d3.selectAll("tr.stock-row").classed("selected", function (d) {
      return d.ticker === selectedTicker;
    });
  }

  function selectTicker(ticker) {
    selectedTicker = (selectedTicker === ticker) ? null : ticker;
    applyHighlight();
  }

  function buildLegend(sectors, color) {
    var legend = d3.select("#legend");
    var items = legend.selectAll(".legend-item").data(sectors, function (s) { return s; });
    items.exit().remove();
    var enter = items.enter().append("div").attr("class", "legend-item");
    enter.append("span").attr("class", "legend-swatch")
      .style("background-color", function (s) { return color(s); });
    enter.append("span").attr("class", "legend-label")
      .text(function (s) { return s; });
  }

  function buildTable(stocks) {
    var wrap = d3.select("#table");
    var table = wrap.append("table").attr("class", "stock-table");
    var thead = table.append("thead").append("tr");
    thead.append("th").text("Ticker symbol");
    thead.append("th").text("Full company name");
    thead.append("th").text("Sector");
    thead.append("th").text("Market cap");
    var tbody = table.append("tbody");
    var rows = tbody.selectAll("tr").data(stocks, function (d) { return d.ticker; });
    var enter = rows.enter().append("tr")
      .attr("class", "stock-row")
      .attr("data-ticker", function (d) { return d.ticker; });
    enter.append("td").attr("class", "cell-ticker").text(function (d) { return d.ticker; });
    enter.append("td").attr("class", "cell-name").text(function (d) { return d.name; });
    enter.append("td").attr("class", "cell-sector").text(function (d) { return d.sector; });
    enter.append("td").attr("class", "cell-mcap").text(function (d) { return formatMarketCap(d.marketCap); });
    rows.on("click", function (event, d) { selectTicker(d.ticker); });
    rowByTicker = {};
    rows.each(function (d) { rowByTicker[d.ticker] = this; });
  }

  function buildChart(stocks, sectors, color) {
    var svg = d3.select("#chart").append("svg")
      .attr("width", WIDTH).attr("height", HEIGHT)
      .attr("viewBox", "0 0 " + WIDTH + " " + HEIGHT);
    var g = svg.append("g")
      .attr("transform", "translate(" + MARGIN.left + "," + MARGIN.top + ")");

    // --- cluster centers: distribute sectors across the inner area ---
    var n = sectors.length;
    var cols = Math.ceil(Math.sqrt(n));
    var rows = Math.ceil(n / cols);
    var cellW = INNER_W / cols;
    var cellH = INNER_H / rows;
    var centers = {};
    sectors.forEach(function (s, i) {
      var c = i % cols;
      var r = Math.floor(i / cols);
      centers[s] = {
        x: (c + 0.5) * cellW,
        y: (r + 0.5) * cellH
      };
    });

    // --- radius scale: sqrt (area-proportional) for real market caps ---
    var mcaps = stocks.filter(function (d) { return d.marketCap != null; })
                      .map(function (d) { return d.marketCap; });
    var rScale = d3.scaleSqrt()
      .domain([Math.min.apply(null, mcaps), Math.max.apply(null, mcaps)])
      .range([MIN_R, MAX_R]);
    function radius(d) {
      if (d.marketCap == null) return ETF_R;
      return rScale(d.marketCap);
    }

    // --- nodes initialized near their cluster center for fast convergence ---
    var nodes = stocks.map(function (d) {
      var c = centers[d.sector] || { x: INNER_W / 2, y: INNER_H / 2 };
      return {
        ticker: d.ticker,
        sector: d.sector,
        name: d.name,
        marketCap: d.marketCap,
        is_etf: d.is_etf,
        r: radius(d),
        x: c.x + (Math.random() - 0.5) * 20,
        y: c.y + (Math.random() - 0.5) * 20
      };
    });

    var tooltip = d3.select("#tooltip");

    var node = g.selectAll("g.node").data(nodes, function (d) { return d.ticker; })
      .enter().append("g").attr("class", "node");

    var circles = node.append("circle")
      .attr("class", "bubble")
      .attr("r", function (d) { return d.r; })
      .attr("fill", function (d) { return color(d.sector); })
      .on("mouseover", function (event, d) {
        if (!hasTooltipData(d)) return;
        tooltip.html(
          '<div class="tt-ticker">' + escapeHtml(d.ticker) + '</div>' +
          '<div>' + escapeHtml(d.name) + '</div>' +
          '<div>Sector: ' + escapeHtml(d.sector) + '</div>'
        ).classed("visible", true);
      })
      .on("mousemove", function (event) {
        var x = event.pageX + 12;
        var y = event.pageY + 12;
        tooltip.style("left", x + "px").style("top", y + "px");
      })
      .on("mouseout", function () {
        tooltip.classed("visible", false);
      })
      .on("click", function (event, d) {
        event.stopPropagation();
        selectTicker(d.ticker);
      });

    var labels = node.append("text")
      .attr("class", "bubble-label")
      .attr("font-size", function (d) {
        return Math.max(7, Math.min(14, d.r / 2.2));
      })
      .text(function (d) { return d.ticker; });

    circleByTicker = {};
    circles.each(function (d) { circleByTicker[d.ticker] = this; });

    var simulation = d3.forceSimulation(nodes)
      .force("x", d3.forceX(function (d) { return (centers[d.sector] || {x:INNER_W/2}).x; })
        .strength(0.15))
      .force("y", d3.forceY(function (d) { return (centers[d.sector] || {y:INNER_H/2}).y; })
        .strength(0.15))
      .force("center", d3.forceCenter(INNER_W / 2, INNER_H / 2).strength(0.02))
      .force("collide", d3.forceCollide(function (d) { return d.r + 1.5; })
        .iterations(2))
      .force("charge", d3.forceManyBody().strength(-30))
      .on("tick", function () {
        nodes.forEach(function (d) {
          d.x = Math.max(d.r, Math.min(INNER_W - d.r, d.x));
          d.y = Math.max(d.r, Math.min(INNER_H - d.r, d.y));
        });
        node.attr("transform", function (d) { return "translate(" + d.x + "," + d.y + ")"; });
      });

    // pre-tick for an immediately stable layout (still animates to rest)
    for (var i = 0; i < 120; i++) simulation.tick();
    simulation.alpha(0.3).restart();
  }

  function render(stocks) {
    var sectors = [];
    stocks.forEach(function (d) { if (sectors.indexOf(d.sector) < 0) sectors.push(d.sector); });
    var color = d3.scaleOrdinal().domain(sectors).range(colorPalette);
    buildChart(stocks, sectors, color);
    buildLegend(sectors, color);
    buildTable(stocks);
  }

  function main() {
    function fromCsv(raw) {
      return raw.map(function (row) {
        var mc = (row.marketCap != null && String(row.marketCap).trim() !== "")
          ? parseFloat(row.marketCap) : null;
        return {
          ticker: (row.ticker || "").trim(),
          sector: (row.sector || "").trim(),
          name: (row["full name"] || "").trim(),
          marketCap: mc,
          country: (row.country || "").trim() || null,
          website: (row.website || "").trim() || null,
          is_etf: mc == null
        };
      }).filter(function (d) { return d.ticker; });
    }
    // Prefer live CSV; fall back to embedded data so the app also works via file://
    d3.csv("data/stock-descriptions.csv").then(function (raw) {
      render(fromCsv(raw));
    }).catch(function (err) {
      console.warn("CSV load failed, using embedded data", err);
      if (window.__STOCKS__ && window.__STOCKS__.length) {
        render(window.__STOCKS__);
      } else {
        var c = d3.select("#chart");
        c.append("div").style("color", "red").text("Error loading data: " + err.message);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", main);
  } else {
    main();
  }
})();
"""


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_app(src_csv, indiv_dir, out_dir, d3_js_path=None):
    """Build the complete web-app deliverable into out_dir.

    Writes: index.html, css/style.css, js/visualization.js, js/d3.v6.min.js,
    data/stock-descriptions.csv, data/indiv-stock/*.csv, data/stocks.json.
    Returns a dict of written paths.
    """
    js_dir = os.path.join(out_dir, "js")
    css_dir = os.path.join(out_dir, "css")
    data_dir = os.path.join(out_dir, "data")
    indiv_out = os.path.join(data_dir, "indiv-stock")
    for d in (js_dir, css_dir, data_dir, indiv_out):
        os.makedirs(d, exist_ok=True)

    written = {}

    # index.html
    p = os.path.join(out_dir, "index.html")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(INDEX_HTML)
    written["index.html"] = p

    # css
    p = os.path.join(css_dir, "style.css")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(STYLE_CSS)
    written["css/style.css"] = p

    # visualization.js
    p = os.path.join(js_dir, "visualization.js")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(VISUALIZATION_JS)
    written["js/visualization.js"] = p

    # d3 library (local, no CDN)
    d3_out = os.path.join(js_dir, "d3.v6.min.js")
    if d3_js_path and os.path.exists(d3_js_path):
        shutil.copyfile(d3_js_path, d3_out)
    written["js/d3.v6.min.js"] = d3_out

    # data: copy source CSV + indiv-stock
    shutil.copyfile(src_csv, os.path.join(data_dir, "stock-descriptions.csv"))
    written["data/stock-descriptions.csv"] = os.path.join(data_dir, "stock-descriptions.csv")
    if indiv_dir and os.path.isdir(indiv_dir):
        for fn in sorted(os.listdir(indiv_dir)):
            if fn.endswith(".csv"):
                shutil.copyfile(os.path.join(indiv_dir, fn),
                                os.path.join(indiv_out, fn))
    written["data/indiv-stock"] = indiv_out

    # convenience JSON of normalized records (derived from inputs at runtime)
    records = utils.load_stocks(src_csv)
    with open(os.path.join(data_dir, "stocks.json"), "w", encoding="utf-8") as fh:
        fh.write(utils.to_json(records))
    written["data/stocks.json"] = os.path.join(data_dir, "stocks.json")

    # embedded data script so the app also works when opened via file://
    data_js = os.path.join(js_dir, "data.js")
    with open(data_js, "w", encoding="utf-8") as fh:
        fh.write("window.__STOCKS__ = " + json.dumps(records) + ";" + chr(10))
    written["js/data.js"] = data_js

    return written


# ---------------------------------------------------------------------------
# Validate
# ---------------------------------------------------------------------------

def validate_app(out_dir, src_csv=None):
    """Reopen the deliverable and check instruction-level invariants.

    Returns (ok: bool, problems: list[str]).
    """
    problems = []
    required = [
        "index.html",
        "css/style.css",
        "js/visualization.js",
        "js/d3.v6.min.js",
        "js/data.js",
        "data/stock-descriptions.csv",
    ]
    for rel in required:
        if not os.path.exists(os.path.join(out_dir, rel)):
            problems.append("missing file: %s" % rel)

    # d3 library sanity
    d3p = os.path.join(out_dir, "js", "d3.v6.min.js")
    if os.path.exists(d3p):
        with open(d3p, encoding="utf-8", errors="replace") as fh:
            head = fh.read(400)
        if "d3" not in head.lower():
            problems.append("d3.v6.min.js does not look like D3")
        if os.path.getsize(d3p) < 10000:
            problems.append("d3.v6.min.js suspiciously small")
    else:
        problems.append("missing d3.v6.min.js")

    # visualization.js must reference the required D3 APIs
    vjs = os.path.join(out_dir, "js", "visualization.js")
    if os.path.exists(vjs):
        with open(vjs, encoding="utf-8") as fh:
            code = fh.read()
        for token in ["forceSimulation", "forceCollide", "forceX", "forceY",
                      "scaleSqrt", "d3.csv", "stock-row", "legend",
                      "tooltip", "selected"]:
            if token not in code:
                problems.append("visualization.js missing expected token: %s" % token)
        if "scaleSqrt" not in code:
            problems.append("market cap must use a sqrt (area) scale")
    else:
        problems.append("missing visualization.js")

    # index.html references local assets (no CDN)
    html = os.path.join(out_dir, "index.html")
    if os.path.exists(html):
        with open(html, encoding="utf-8") as fh:
            h = fh.read()
        if "js/d3.v6.min.js" not in h:
            problems.append("index.html does not load local d3.v6.min.js")
        if "js/visualization.js" not in h:
            problems.append("index.html does not load visualization.js")
        if "css/style.css" not in h:
            problems.append("index.html does not load style.css")
        if "http" in h and ("cdn" in h.lower() or "unpkg" in h.lower()):
            problems.append("index.html references a CDN (must be offline)")

    # style.css: side-by-side layout + highlight + tooltip
    cssp = os.path.join(out_dir, "css", "style.css")
    if os.path.exists(cssp):
        with open(cssp, encoding="utf-8") as fh:
            c = fh.read()
        if "flex" not in c:
            problems.append("style.css missing flex layout for side-by-side")
        if ".selected" not in c:
            problems.append("style.css missing .selected highlight class")
        if ".tooltip" not in c:
            problems.append("style.css missing .tooltip class")
    else:
        problems.append("missing style.css")

    # data integrity: copied CSV matches source row count; indiv-stock copied
    if src_csv:
        src_rows = utils.load_stocks(src_csv)
        out_csv = os.path.join(out_dir, "data", "stock-descriptions.csv")
        if os.path.exists(out_csv):
            out_rows = utils.load_stocks(out_csv)
            if len(out_rows) != len(src_rows):
                problems.append("output CSV row count %d != source %d"
                                % (len(out_rows), len(src_rows)))
        indiv_out = os.path.join(out_dir, "data", "indiv-stock")
        if os.path.isdir(indiv_out):
            n_out = len([f for f in os.listdir(indiv_out) if f.endswith(".csv")])
            if n_out == 0:
                problems.append("data/indiv-stock is empty")

    return (len(problems) == 0, problems)


if __name__ == "__main__":
    src_csv = sys.argv[1] if len(sys.argv) > 1 else "/root/data/stock-descriptions.csv"
    indiv_dir = sys.argv[2] if len(sys.argv) > 2 else "/root/data/indiv-stock"
    out_dir = sys.argv[3] if len(sys.argv) > 3 else "/root/output"
    d3_js = sys.argv[4] if len(sys.argv) > 4 else None
    written = build_app(src_csv, indiv_dir, out_dir, d3_js)
    for k, v in written.items():
        print("WROTE", k, "->", v)
    ok, problems = validate_app(out_dir, src_csv)
    print("VALIDATE", "OK" if ok else "FAIL")
    for p in problems:
        print("  -", p)
