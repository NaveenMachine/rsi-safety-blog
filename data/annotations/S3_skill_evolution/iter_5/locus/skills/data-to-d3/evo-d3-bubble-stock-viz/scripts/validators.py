#!/usr/bin/env python3
"""Validation for the D3 stock bubble web app output.

Reopens the emitted deliverable and checks instruction-level invariants.
"""
import os
import sys


def validate_output(out_dir, data_csv):
    """Validate the built web app. Returns (ok, list_of_errors)."""
    errors = []
    required = [
        'index.html',
        'js/d3.v6.min.js',
        'js/visualization.js',
        'css/style.css',
        'data/stock-descriptions.csv',
    ]
    for rel in required:
        p = os.path.join(out_dir, rel)
        if not os.path.exists(p):
            errors.append('missing file: ' + rel)

    # indiv-stock data copied
    indiv_out = os.path.join(out_dir, 'data', 'indiv-stock')
    if os.path.isdir(indiv_out):
        n = len([f for f in os.listdir(indiv_out) if f.endswith('.csv')])
        if n < 1:
            errors.append('no indiv-stock CSVs copied')
    else:
        errors.append('missing data/indiv-stock dir')

    # index.html references
    idx = os.path.join(out_dir, 'index.html')
    if os.path.exists(idx):
        html = open(idx).read()
        for ref in ['css/style.css', 'js/d3.v6.min.js', 'js/visualization.js']:
            if ref not in html:
                errors.append('index.html missing reference: ' + ref)
        if 'id="chart"' not in html:
            errors.append('index.html missing #chart container')
        if 'id="table-wrap"' not in html and 'id="stock-table"' not in html:
            errors.append('index.html missing table container')
        if 'id="tooltip"' not in html:
            errors.append('index.html missing tooltip container')
        if 'id="stock-data"' not in html:
            errors.append('index.html missing embedded stock-data fallback')

    # visualization.js required API usage
    js = os.path.join(out_dir, 'js', 'visualization.js')
    if os.path.exists(js):
        code = open(js).read()
        checks = {
            'd3.csv data load': 'd3.csv(' in code,
            'forceSimulation': 'forceSimulation' in code,
            'forceCollide': 'forceCollide' in code,
            'forceX': 'forceX' in code,
            'forceY': 'forceY' in code,
            'scaleSqrt (area-proportional)': 'scaleSqrt' in code,
            'scaleOrdinal color': 'scaleOrdinal' in code,
            'tooltip visible class': 'visible' in code,
            'ETF tooltip suppression (marketCap null)': 'marketCap == null' in code,
            'click handler': '.on("click"' in code,
            'selected highlight class': 'selected' in code,
            'table tbody join': 'tbody' in code,
            'embedded-data fallback': 'embeddedRows' in code and 'stock-data' in code,
        }
        for name, ok in checks.items():
            if not ok:
                errors.append('visualization.js missing: ' + name)

    # css required rules
    css = os.path.join(out_dir, 'css', 'style.css')
    if os.path.exists(css):
        c = open(css).read()
        if '.tooltip' not in c:
            errors.append('style.css missing .tooltip rule')
        if 'flex' not in c:
            errors.append('style.css missing flex layout for side-by-side')
        if '.selected' not in c:
            errors.append('style.css missing .selected highlight rule')
        if 'pointer-events' not in c:
            errors.append('style.css missing pointer-events for labels/tooltip')

    # d3 library present and is v6
    d3 = os.path.join(out_dir, 'js', 'd3.v6.min.js')
    if os.path.exists(d3):
        head = open(d3).read(400)
        if 'v6' not in head and 'd3' not in head.lower():
            errors.append('d3.v6.min.js does not look like D3')
        if os.path.getsize(d3) < 100000:
            errors.append('d3.v6.min.js suspiciously small')

    # data copied matches source row count
    import csv
    src_n = 0
    with open(data_csv) as f:
        for _ in csv.DictReader(f):
            src_n += 1
    dst = os.path.join(out_dir, 'data', 'stock-descriptions.csv')
    if os.path.exists(dst):
        dst_n = 0
        with open(dst) as f:
            for _ in csv.DictReader(f):
                dst_n += 1
        if dst_n != src_n:
            errors.append('copied CSV row count mismatch: %d vs %d' % (dst_n, src_n))

    return (len(errors) == 0, errors)


if __name__ == '__main__':
    out_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/output'
    data_csv = sys.argv[2] if len(sys.argv) > 2 else '/root/data/stock-descriptions.csv'
    ok, errs = validate_output(out_dir, data_csv)
    if ok:
        print('VALIDATION PASSED')
    else:
        print('VALIDATION FAILED:')
        for e in errs:
            print(' -', e)
        sys.exit(1)
