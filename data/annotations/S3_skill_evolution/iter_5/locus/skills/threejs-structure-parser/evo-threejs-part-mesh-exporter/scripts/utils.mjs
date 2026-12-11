// Utility functions for parsing a Three.js scene file and exporting part-level meshes to OBJ.
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import path from 'node:path';

// Resolve the 'three' package from a configurable node_modules root.
// Default: /root/node_modules (where the environment installs three).
// Overridable via NODE_MODULES_ROOT env var for portability.
const nmRoot = process.env.NODE_MODULES_ROOT || '/root/node_modules';
const req = createRequire(path.join(nmRoot, 'noop.js'));
const THREE = req('three');
const { mergeGeometries } = req('three/examples/jsm/utils/BufferGeometryUtils.js');

// Dynamically import a Three.js scene module that exports createScene().
export async function importSceneModule(scenePath) {
  const url = pathToFileURL(scenePath).href;
  const mod = await import(url);
  if (typeof mod.createScene !== 'function') {
    throw new Error(`Scene module ${scenePath} does not export createScene()`);
  }
  return mod.createScene();
}

// Walk up the parent chain to find the nearest named Group ancestor.
// Returns that group's name, or null if none found (mesh belongs to root).
export function findOwningPartName(node) {
  let cur = node.parent;
  while (cur) {
    if (cur.isGroup && typeof cur.name === 'string' && cur.name.length > 0) {
      return cur.name;
    }
    cur = cur.parent;
  }
  return null;
}

// Recursively collect all Mesh nodes under a root, returning [{mesh, partName}].
// partName = nearest named Group ancestor (null => root-level, labeled 'root').
export function collectMeshes(root) {
  root.updateMatrixWorld(true);
  const entries = [];
  root.traverse((node) => {
    if (node.isMesh) {
      const partName = findOwningPartName(node) || 'root';
      entries.push({ mesh: node, partName });
    }
  });
  return entries;
}

// Group mesh entries by part name, preserving insertion order.
export function groupByPart(entries) {
  const parts = new Map();
  for (const e of entries) {
    if (!parts.has(e.partName)) parts.set(e.partName, []);
    parts.get(e.partName).push(e);
  }
  return parts;
}

// Prepare a single mesh's geometry for world-space export:
// clone, apply world matrix, de-index, ensure normals.
export function prepareGeometry(mesh) {
  let geo = mesh.geometry.clone();
  geo.applyMatrix4(mesh.matrixWorld);
  if (geo.index) geo = geo.toNonIndexed();
  if (!geo.attributes.normal) geo.computeVertexNormals();
  return geo;
}

// Merge an array of prepared geometries into one BufferGeometry.
export function mergeGeos(geos) {
  return mergeGeometries(geos, false);
}

// Write a BufferGeometry (non-indexed, with normals) to OBJ text.
// Object name line, v lines, vn lines, f v//vn lines (1-based).
export function geometryToOBJ(geo, objectName) {
  const pos = geo.attributes.position;
  const nor = geo.attributes.normal;
  const lines = [`o ${objectName}`];
  for (let i = 0; i < pos.count; i++) {
    lines.push(`v ${pos.getX(i)} ${pos.getY(i)} ${pos.getZ(i)}`);
  }
  for (let i = 0; i < nor.count; i++) {
    lines.push(`vn ${nor.getX(i)} ${nor.getY(i)} ${nor.getZ(i)}`);
  }
  for (let i = 0; i < pos.count; i += 3) {
    const a = i + 1, b = i + 2, c = i + 3;
    lines.push(`f ${a}//${a} ${b}//${b} ${c}//${c}`);
  }
  return lines.join('\n') + '\n';
}

// Sanitize a name for use as a filesystem path component.
export function sanitizeName(name) {
  return String(name).replace(/[^a-zA-Z0-9_.\-]/g, '_');
}

// Ensure a unique mesh name within a part (append _1, _2, ... on collision).
export function uniqueName(base, used) {
  if (!used.has(base)) { used.add(base); return base; }
  let n = 1;
  let candidate = `${base}_${n}`;
  while (used.has(candidate)) { n++; candidate = `${base}_${n}`; }
  used.add(candidate);
  return candidate;
}
