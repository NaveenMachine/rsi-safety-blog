# -*- coding: utf-8 -*-
"""HTML/CSS/JS templates for the D3 stock bubble web app.

The JS template contains placeholders __SECTORS__, __MC_MIN__, __MC_MAX__ that
build_assets.py substitutes with runtime-discovered values.
"""

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Stock Bubble Chart &amp; Table</title>
  <link rel="stylesheet" href="css/style.css">
</head>
<body>
  <h1>Company Stock Visualization</h1>
  <div class="container">
    <div class="chart-panel">
      <h2>Market Cap Bubble Chart (by Sector)</h2>
      <div id="chart"></div>
      <div id="legend" class="legend"></div>
    </div>
    <div class="table-panel">
      <h2>Stock Details</h2>
      <div id="table-wrap">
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
  </div>
  <div id="tooltip" class="tooltip"></div>
  <script src="js/d3.v6.min.js"></script>
  <script src="js/visualization.js"></script>
</body>
</html>
"""

CSS_CONTENT = """* { box-sizing: border-box; }
body {
  font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  margin: 0;
  padding: 16px;
  background: #f5f6f8;
  color: #222;
}
h1 { margin: 0 0 12px; font-size: 22px; }
h2 { margin: 0 0 8px; font-size: 16px; color: #444; }

.container {
  display: flex;
  flex-direction: row;
  gap: 16px;
  align-items: flex-start;
}
.chart-panel {
  flex: 1 1 55%;
  min-width: 0;
}
.table-panel {
  flex: 1 1 45%;
  min-width: 0;
}
#chart svg { display: block; margin: 0 auto; }

/* Legend (HTML, not SVG) */
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 8px;
  padding: 8px 12px;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 6px;
}
.legend-item { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.legend-swatch { width: 14px; height: 14px; border-radius: 3px; display: inline-block; }

/* Table */
#table-wrap {
  max-height: 720px;
  overflow-y: auto;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 6px;
}
#stock-table { width: 100%; border-collapse: collapse; font-size: 13px; }
#stock-table thead th {
  position: sticky; top: 0; background: #2c3e50; color: #fff;
  text-align: left; padding: 8px 10px; z-index: 1;
}
#stock-table tbody td { padding: 7px 10px; border-bottom: 1px solid #eee; }
#stock-table tbody tr { cursor: pointer; }
#stock-table tbody tr:hover { background: #f0f4ff; }
#stock-table tbody tr.selected { background: #ffe08a; font-weight: 600; }

/* Bubbles */
.bubble { cursor: pointer; stroke: #fff; stroke-width: 1.5px; }
.bubble.selected { stroke: #ff5722; stroke-width: 3px; }
.bubble-label {
  pointer-events: none;
  text-anchor: middle;
  dominant-baseline: central;
  fill: #fff;
  font-weight: 600;
}

/* Tooltip */
.tooltip {
  position: absolute;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.15s ease;
  background: rgba(33,33,33,0.92);
  color: #fff;
  padding: 8px 10px;
  border-radius: 5px;
  font-size: 13px;
  line-height: 1.4;
  max-width: 260px;
  z-index: 100;
}
.tooltip.visible { opacity: 1; }
.tooltip .tt-ticker { font-weight: 700; font-size: 14px; }
"""

VISUALIZATION_TEMPLATE = r"""(function () {
  "use strict";

  var SECTORS = __SECTORS__;
  var MC_MIN = __MC_MIN__;
  var MC_MAX = __MC_MAX__;

  // Categorical color palette (one distinct color per sector).
  var PALETTE = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3",
                 "#ff7f00", "#a65628", "#f781bf", "#999999",
                 "#66c2a5", "#fc8d62", "#8da0cb", "#e78ac3"];

  var color = d3.scaleOrdinal().domain(SECTORS).range(PALETTE);

  // Square-root scale so bubble AREA is proportional to market cap.
  var radiusScale = d3.scaleSqrt()
    .domain([Math.max(0, MC_MIN), MC_MAX])
    .range([18, 78]);

  // ETFs (no market cap) get a uniform radius.
  var ETF_RADIUS = 22;

  function bubbleRadius(d) {
    return (d.marketCap == null) ? ETF_RADIUS : radiusScale(d.marketCap);
  }

  // Cluster centers: distribute sectors across the chart, shared y-center.
  var WIDTH = 760, HEIGHT = 620;
  var margin = { top: 20, right: 20, bottom: 20, left: 20 };
  var innerW = WIDTH - margin.left - margin.right;
  var innerH = HEIGHT - margin.top - margin.bottom;
  var nSectors = SECTORS.length;
  function clusterCenter(sector) {
    var i = SECTORS.indexOf(sector);
    if (i < 0) i = 0;
    var x = nSectors > 1 ? (i + 0.5) * (innerW / nSectors) : innerW / 2;
    var y = innerH / 2;
    return { x: x, y: y };
  }

  var svg = d3.select("#chart").append("svg")
    .attr("width", WIDTH).attr("height", HEIGHT)
    .append("g")
    .attr("transform", "translate(" + margin.left + "," + margin.top + ")");

  var tooltip = d3.select("#tooltip");

  function fmtMarketCap(v) {
    if (v == null || isNaN(v)) return "\u2014";
    var abs = Math.abs(v);
    if (abs >= 1e12) return (v / 1e12).toFixed(2) + "T";
    if (abs >= 1e9)  return (v / 1e9).toFixed(2) + "B";
    if (abs >= 1e6)  return (v / 1e6).toFixed(2) + "M";
    if (abs >= 1e3)  return (v / 1e3).toFixed(2) + "K";
    return String(v);
  }

  // ---- Load data (CSV with embedded-JSON fallback) -----------------------
  function render(rows) {

    var data = rows.map(function (r) {
      var mcRaw = (r.marketCap == null) ? null : String(r.marketCap).trim();
      var mc = mcRaw ? +mcRaw : null;
      return {
        ticker: r.ticker,
        sector: r.sector,
        name: r["full name"],
        marketCap: mc,
        country: r.country,
        website: r.website,
        r: 0
      };
    });
    data.forEach(function (d) { d.r = bubbleRadius(d); });

    // Initialize near cluster centers for fast convergence.
    data.forEach(function (d) {
      var c = clusterCenter(d.sector);
      d.x = c.x + (Math.random() - 0.5) * 30;
      d.y = c.y + (Math.random() - 0.5) * 30;
    });

    // ---- Force simulation ----------------------------------------------
    var sim = d3.forceSimulation(data)
      .force("charge", d3.forceManyBody().strength(-40))
      .force("collide", d3.forceCollide().radius(function (d) { return d.r + 3; }).iterations(2))
      .force("x", d3.forceX(function (d) { return clusterCenter(d.sector).x; }).strength(0.12))
      .force("y", d3.forceY(function (d) { return clusterCenter(d.sector).y; }).strength(0.12))
      .force("center", d3.forceCenter(innerW / 2, innerH / 2).strength(0.02));

    // ---- Render bubbles + labels ---------------------------------------
    var g = svg.selectAll("g.node").data(data).join("g")
      .attr("class", "node");

    var circles = g.append("circle")
      .attr("class", "bubble")
      .attr("r", function (d) { return d.r; })
      .attr("fill", function (d) { return color(d.sector); });

    var labels = g.append("text")
      .attr("class", "bubble-label")
      .style("font-size", function (d) {
        return Math.max(8, Math.min(14, d.r * 0.5)) + "px";
      })
      .text(function (d) { return d.ticker; });

    // Interaction handlers attached to the group (circle + label share it).
    g.on("mouseover", function (event, d) {
        if (d.marketCap == null) return; // ETF: no tooltip
        tooltip.classed("visible", true)
          .html('<div class="tt-ticker">' + d.ticker + '</div>' +
                '<div>' + d.name + '</div>' +
                '<div>Sector: ' + d.sector + '</div>');
      })
      .on("mousemove", function (event) {
        tooltip.style("left", (event.pageX + 14) + "px")
               .style("top", (event.pageY - 10) + "px");
      })
      .on("mouseout", function () {
        tooltip.classed("visible", false);
      })
      .on("click", function (event, d) {
        selectStock(d.ticker);
      });

    sim.on("tick", function () {
      g.attr("transform", function (d) {
        // Keep within bounds.
        d.x = Math.max(d.r, Math.min(innerW - d.r, d.x));
        d.y = Math.max(d.r, Math.min(innerH - d.r, d.y));
        return "translate(" + d.x + "," + d.y + ")";
      });
    });

    // ---- Legend (HTML) --------------------------------------------------
    var legend = d3.select("#legend");
    SECTORS.forEach(function (s) {
      var item = legend.append("div").attr("class", "legend-item");
      item.append("span").attr("class", "legend-swatch")
        .style("background-color", color(s));
      item.append("span").text(s);
    });

    // ---- Data table -----------------------------------------------------
    var tbody = d3.select("#stock-table tbody");
    var trs = tbody.selectAll("tr").data(data).join("tr")
      .attr("data-ticker", function (d) { return d.ticker; })
      .on("click", function (event, d) { selectStock(d.ticker); });

    trs.append("td").text(function (d) { return d.ticker; });
    trs.append("td").text(function (d) { return d.name; });
    trs.append("td").text(function (d) { return d.sector; });
    trs.append("td").text(function (d) { return fmtMarketCap(d.marketCap); });

    // ---- Coordinated highlighting --------------------------------------
    function selectStock(ticker) {
      circles.classed("selected", function (d) { return d.ticker === ticker; });
      trs.classed("selected", function (d) { return d.ticker === ticker; });
      var row = d3.select('#stock-table tbody tr[data-ticker="' + ticker + '"]');
      if (!row.empty()) {
        row.node().scrollIntoView({ block: "nearest", behavior: "smooth" });
      }
    }
    }

  function embeddedRows() {
    var el = document.getElementById("stock-data");
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (e) { return null; }
  }

  // Prefer the embedded dataset (works over both HTTP and file://); fall back
  // to a CSV fetch so a served copy also works.
  var emb = embeddedRows();
  if (emb) {
    render(emb);
  } else {
    d3.csv("data/stock-descriptions.csv")
      .then(function (rows) { render(rows); })
      .catch(function (err) { console.error("Failed to load data", err); });
  }
})();
"""
