// Pure layout helpers for the hand-rolled SVG charts.

// Squarified treemap. items: [{value}] → rects [{x,y,w,h}] in the same order.
export function squarify(items, x, y, w, h) {
  let total = items.reduce((a, i) => a + i.value, 0);
  const rects = [];
  const sorted = items.map((it, idx) => ({ v: it.value, idx })).sort((a, b) => b.v - a.v);
  let i = 0;
  while (i < sorted.length && total > 0) {
    const horizontal = w >= h;
    const side = horizontal ? h : w;
    let row = [], rowSum = 0, bestWorst = Infinity;
    for (let j = i; j < sorted.length; j++) {
      const cand = row.concat([sorted[j]]);
      const sum = rowSum + sorted[j].v;
      const thick = (sum / total) * (horizontal ? w : h);
      let worst = 0;
      cand.forEach((c) => {
        const l = (c.v / sum) * side;
        worst = Math.max(worst, thick / l, l / thick);
      });
      if (worst <= bestWorst) { row = cand; rowSum = sum; bestWorst = worst; } else break;
    }
    const thickness = (rowSum / total) * (horizontal ? w : h);
    let off = 0;
    row.forEach((c) => {
      const l = (c.v / rowSum) * side;
      rects[c.idx] = horizontal ? { x, y: y + off, w: thickness, h: l } : { x: x + off, y, w: l, h: thickness };
      off += l;
    });
    if (horizontal) { x += thickness; w -= thickness; } else { y += thickness; h -= thickness; }
    total -= rowSum;
    i += row.length;
  }
  return rects;
}

// Truncate a label so it fits `width` px at ~`perChar` px per character; '' if even 3 chars don't fit.
export function fitText(label, width, perChar) {
  const max = Math.floor(width / perChar);
  if (max >= label.length) return label;
  if (max < 4) return '';
  return label.slice(0, max - 1) + '…';
}

// Deterministic circle packing: place circles on a spiral from the centre, largest first.
export function packCircles(nodes, W, H) {
  const placed = [];
  nodes.forEach((nd) => {
    let a = 0, d = 0, ok = false;
    while (!ok) {
      nd.x = W / 2 + d * Math.cos(a);
      nd.y = H / 2 + d * Math.sin(a);
      ok = placed.every((p) => Math.hypot(p.x - nd.x, p.y - nd.y) >= p.r + nd.r + 3)
        && nd.x - nd.r >= 0 && nd.x + nd.r <= W && nd.y - nd.r >= 0 && nd.y + nd.r <= H;
      a += 0.35; d += 1.2;
      if (d > 400) ok = true;
    }
    placed.push(nd);
  });
  return placed;
}
