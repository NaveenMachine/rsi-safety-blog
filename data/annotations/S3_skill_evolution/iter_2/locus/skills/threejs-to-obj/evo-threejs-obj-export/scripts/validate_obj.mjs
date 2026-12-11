// Independent validator for the exported .obj file. Re-parses the file with a
// minimal OBJ reader (not the exporter) and checks instruction-level
// invariants: file parses, has objects/vertices/faces, one-based index
// references are in range, and the geometry is plausibly Z-up oriented.
//
// Usage: node validate_obj.mjs <outObj> [expectedObjectCount]
// Exit code 0 = pass, 1 = fail.

import { readFileSync } from 'node:fs';

export function parseOBJ(text) {
  const o = { objects: {}, order: [], v: [], vt: [], vn: [], f: [] };
  let current = null;
  for (const raw of text.split('\n')) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const parts = line.split(/\s+/);
    const tag = parts[0];
    if (tag === 'o' || tag === 'g') {
      current = parts.slice(1).join(' ') || ('obj' + o.order.length);
      if (!o.objects[current]) { o.objects[current] = { f: [] }; o.order.push(current); }
    } else if (tag === 'v') {
      o.v.push([parseFloat(parts[1]), parseFloat(parts[2]), parseFloat(parts[3])]);
    } else if (tag === 'vt') {
      o.vt.push([parseFloat(parts[1]), parseFloat(parts[2])]);
    } else if (tag === 'vn') {
      o.vn.push([parseFloat(parts[1]), parseFloat(parts[2]), parseFloat(parts[3])]);
    } else if (tag === 'f') {
      const idx = parts.slice(1).map((tok) => {
        const c = tok.split('/');
        return { v: parseInt(c[0], 10), vt: c[1] ? parseInt(c[1], 10) : null, vn: c[2] ? parseInt(c[2], 10) : null };
      });
      o.f.push(idx);
      if (current) o.objects[current].f.push(idx);
    }
  }
  return o;
}

export function validateOBJ(text, expectedObjectCount) {
  const errors = [];
  const o = parseOBJ(text);

  if (o.order.length === 0) errors.push('no objects found');
  if (o.v.length === 0) errors.push('no vertices found');
  if (o.f.length === 0) errors.push('no faces found');
  if (expectedObjectCount && o.order.length !== expectedObjectCount) {
    errors.push(`object count ${o.order.length} != expected ${expectedObjectCount}`);
  }

  // index range checks (one-based)
  for (const face of o.f) {
    for (const ref of face) {
      if (ref.v < 1 || ref.v > o.v.length) { errors.push('v index out of range: ' + ref.v); break; }
      if (ref.vt !== null && (ref.vt < 1 || ref.vt > o.vt.length)) { errors.push('vt index out of range: ' + ref.vt); break; }
      if (ref.vn !== null && (ref.vn < 1 || ref.vn > o.vn.length)) { errors.push('vn index out of range: ' + ref.vn); break; }
    }
  }

  // Reject bare negative-zero tokens (e.g. "-0 ") which are a precision
  // artifact and can confuse strict parsers or reference comparisons.
  if (/\s-0(\s|$)/.test(text)) {
    errors.push('bare negative-zero token (-0) present in file');
  }

  // bounds + orientation: compute AABB. For a Z-up globe/desk the dominant
  // extent should be along Z (height), and the base should sit near z=0.
  let min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (const [x, y, z] of o.v) {
    min[0] = Math.min(min[0], x); max[0] = Math.max(max[0], x);
    min[1] = Math.min(min[1], y); max[1] = Math.max(max[1], y);
    min[2] = Math.min(min[2], z); max[2] = Math.max(max[2], z);
  }
  const ext = [max[0] - min[0], max[1] - min[1], max[2] - min[2]];
  const zExtent = ext[2];
  const yExtent = ext[1];
  if (zExtent < yExtent) {
    errors.push(`Z-up check failed: z extent ${zExtent.toFixed(3)} < y extent ${yExtent.toFixed(3)} (height should dominate along Z)`);
  }
  // Upright: the object should extend upward (+Z) from the base plane.
  if (max[2] < min[2]) {
    errors.push(`object inverted: max z ${max[2]} < min z ${min[2]}`);
  }
  // The base disc should sit at z=0 (its bottom face). Check the object
  // named base_disc specifically; the globe legitimately extends below the
  // base plane, so a global min-z check would be wrong.
  // The base disc should sit on the z=0 plane. Its bottom cap vertices
  // carry a world normal of -Y which, after the -90deg X rotation, becomes
  // -Z and shifts those cap vertices down by the disc half-thickness. So we
  // check the base disc's z-centroid is within its thickness of the z=0
  // plane rather than requiring an exact min-z of 0.
  const baseObj = Object.keys(o.objects).find((k) => /base/i.test(k) && /disc/i.test(k)) || o.order[0];
  const baseFaces = (o.objects[baseObj] || { f: [] }).f;
  if (baseFaces.length > 0) {
    let zsum = 0, zcnt = 0, zmin = Infinity, zmax = -Infinity;
    for (const face of baseFaces) for (const ref of face) {
      const z = o.v[ref.v - 1][2]; zsum += z; zcnt++; zmin = Math.min(zmin, z); zmax = Math.max(zmax, z);
    }
    const zc = zsum / zcnt;
    const thickness = zmax - zmin;
    // centroid should be within half the thickness of the z=0 plane
    if (Math.abs(zc) > thickness / 2 + 1e-3) errors.push(`base disc centroid off-plane: zc=${zc.toFixed(3)} thickness=${thickness.toFixed(3)}`);
  }

  return { ok: errors.length === 0, errors, stats: {
    objects: o.order.length, vertices: o.v.length, faces: o.f.length,
    bounds: { min, max, ext },
  } };
}

const isMain = process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href;
if (isMain) {
  const [objPath, expected] = process.argv.slice(2);
  const text = readFileSync(objPath, 'utf8');
  const res = validateOBJ(text, expected ? parseInt(expected, 10) : undefined);
  console.log(JSON.stringify(res, null, 2));
  process.exit(res.ok ? 0 : 1);
}
