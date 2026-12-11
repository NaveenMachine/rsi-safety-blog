"""Reusable helpers for the D3 v6 stock bubble-chart + table web app.

These are small, independently testable functions. The end-to-end entry point
lives in build.py (build_app / validate_app).
"""
import csv
import json
import os

# Public domain: D3 v6 categorical palette (d3.schemeTable10 / category10 style)
SECTOR_PALETTE = [
    "#4477aa", "#ee6677", "#228833", "#ccbb44", "#66ccee",
    "#aa3377", "#bbbbbb", "#44aa99", "#999933", "#ee8866",
]

# Columns we keep from the source CSV for the visualization.
KEEP_FIELDS = ["ticker", "sector", "full name", "marketCap",
               "country", "website"]


def _to_number(value):
    """Convert a CSV string to a float, or None if empty/missing.

    An empty string must become None (not 0) so scales and comparisons
    behave correctly for entities that lack the field (e.g. ETFs).
    """
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_stocks(csv_path):
    """Load the stock-descriptions CSV into a list of normalized dicts.

    Each record keeps: ticker, sector, name, marketCap (float|None),
    country (str|None), website (str|None), and is_etf (bool).
    is_etf is derived at runtime from a missing marketCap (and/or the
    sector label) so the rule is generic, not hard-coded to specific
    tickers.
    """
    with open(csv_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        # Drop the leading unnamed index column if present.
        records = []
        for row in reader:
            row = {k: (v if v is not None else "") for k, v in row.items()}
            ticker = (row.get("ticker") or "").strip()
            if not ticker:
                continue
            market_cap = _to_number(row.get("marketCap"))
            country = (row.get("country") or "").strip() or None
            website = (row.get("website") or "").strip() or None
            name = (row.get("full name") or "").strip()
            sector = (row.get("sector") or "").strip()
            is_etf = market_cap is None
            records.append({
                "ticker": ticker,
                "sector": sector,
                "name": name,
                "marketCap": market_cap,
                "country": country,
                "website": website,
                "is_etf": is_etf,
            })
    return records


def unique_sectors(records):
    """Return sectors in stable first-seen order."""
    seen = []
    for r in records:
        if r["sector"] not in seen:
            seen.append(r["sector"])
    return seen


def format_market_cap(value):
    """Format a market-cap number as a human-readable suffix string.

    Examples: 1.641e12 -> "1.64T", 1.932e11 -> "193.2B".
    Returns "-" for None/missing (ETFs).
    """
    if value is None:
        return "-"
    v = float(value)
    if v < 0:
        v = abs(v)
    for suffix, threshold in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if v >= threshold:
            num = v / threshold
            if num >= 100:
                return "%.0f%s" % (num, suffix)
            if num >= 10:
                return "%.1f%s" % (num, suffix)
            return "%.2f%s" % (num, suffix)
    return "%.0f" % v


def sector_color(sector, sectors):
    """Map a sector to a palette color, consistent for chart and legend."""
    try:
        idx = sectors.index(sector)
    except ValueError:
        idx = 0
    return SECTOR_PALETTE[idx % len(SECTOR_PALETTE)]


def to_json(records):
    """Serialize records for embedding / writing to a data JSON file."""
    return json.dumps(records, indent=2)
