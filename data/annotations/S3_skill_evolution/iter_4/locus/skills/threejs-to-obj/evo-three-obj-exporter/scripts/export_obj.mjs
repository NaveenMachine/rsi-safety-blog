// End-to-end Three.js -> OBJ exporter.
// Bakes full world transforms, composes per-instance transforms for InstancedMesh,
// and applies a -90 degree X rotation (Y-up -> Z-up, Blender convention) to
// positions, normals, and face winding.
//
// Usage: node export_obj.mjs <input.mjs> <output.obj>
//   input.mjs must default-export (or named-export createScene) a function that
//   returns a THREE.Object3D scene graph.

import * as THREE from 'three';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

// --- Coordinate conversion: Y-up (three.js) -> Z-up (Blender) via -90 deg about X ---
//   x' =  x
//   y' =  z
//   z' = -y
// A -90 deg X rotation is a proper rotation (det=+1), so it preserves handedness.
// Applying the SAME matrix to both position and normal keeps dot products (and
// therefore outward orientation) consistent; the mesh's local winding is already
// right-handed, so no face reordering is required.
export function yUpToZUp([x, y, z]) {
  return [x, z, -y];
}

// Build the -90 deg X-rotation matrix (column-major THREE.Matrix4). For reference
// and for callers that want to apply it via applyMatrix4.
export function makeXMinus90Matrix() {
  // Rotation about X by -90 deg:
  //   [1  0  0]
  //   [0  0  1]
  //   [0 -1  0]
  const m = new THREE.Matrix4();
  m.makeRotationX(-Math.PI / 2);
  return m;
}

// Extract position/normal/uv/index arrays from a BufferGeometry.
export function readGeometry(geometry) {
  const pos = geometry.getAttribute('position');
  const nor = geometry.getAttribute('normal');
  const uv = geometry.getAttribute('uv');
  const idx = geometry.getIndex();
  return {
    positions: pos ? Array.from(pos.array) : null,
    normals: nor ? Array.from(nor.array) : null,
    uvs: uv ? Array.from(uv.array) : null,
    indices: idx ? Array.from(idx.array) : null,
    positionCount: pos ? pos.count : 0,
  };
}

// Transform a single vertex + normal by a 4x4 matrix (mat as 16-element array,
// column-major, matching THREE.Matrix4.elements). Returns [x,y,z, nx,ny,nz].
export function transformVertex(mat, x, y, z, nx, ny, nz) {
  const e = mat;
  const wx = e[0]*x + e[4]*y + e[8]*z + e[12];
  const wy = e[1]*x + e[5]*y + e[9]*z + e[13];
  const wz = e[2]*x + e[6]*y + e[10]*z + e[14];
  // normal via normal matrix (upper-left 3x3, then normalize)
  let tx = e[0]*nx + e[4]*ny + e[8]*nz;
  let ty = e[1]*nx + e[5]*ny + e[9]*nz;
  let tz = e[2]*nx + e[6]*ny + e[10]*nz;
  const len = Math.hypot(tx, ty, tz) || 1;
  return [wx, wy, wz, tx/len, ty/len, tz/len];
}

// Compose two 4x4 column-major matrices: result = a * b.
export function multiplyMat4(a, b) {
  const r = new Array(16).fill(0);
  for (let c = 0; c < 4; c++) {
    for (let row = 0; row < 4; row++) {
      let s = 0;
      for (let k = 0; k < 4; k++) {
        s += a[k*4+row] * b[c*4+k];
      }
      r[c*4+row] = s;
    }
  }
  return r;
}

// The main export. scene = a THREE.Object3D. Returns the OBJ text.
export function exportSceneToOBJ(scene) {
  const rot = makeXMinus90Matrix();
  scene.updateMatrixWorld(true);

  let out = '# Exported from Three.js, converted to Z-up (Blender) via -90 deg X rotation\n';
  let indexVertex = 0, indexVertexUvs = 0, indexNormals = 0;

  function emitMesh(geometry, worldMat, name) {
    const g = readGeometry(geometry);
    // combined matrix: world * rotation
    const combined = multiplyMat4(worldMat, rot.elements);
    out += 'o ' + name + '\n';
    const hasUv = g.uvs !== null;
    const hasNor = g.normals !== null;
    for (let i = 0; i < g.positionCount; i++) {
      const [wx, wy, wz, nx, ny, nz] = transformVertex(
        combined, g.positions[i*3], g.positions[i*3+1], g.positions[i*3+2],
        hasNor ? g.normals[i*3] : 0, hasNor ? g.normals[i*3+1] : 0, hasNor ? g.normals[i*3+2] : 0
      );
      out += 'v ' + wx + ' ' + wy + ' ' + wz + '\n';
      if (hasUv) out += 'vt ' + g.uvs[i*2] + ' ' + g.uvs[i*2+1] + '\n';
      if (hasNor) out += 'vn ' + nx + ' ' + ny + ' ' + nz + '\n';
    }
    const baseV = indexVertex;
    const baseT = indexVertexUvs;
    const baseN = indexNormals;

    const face = (j) => {
      const v = baseV + j;
      if (hasNor && hasUv) return v + '/' + (baseT + j) + '/' + (baseN + j);
      if (hasNor) return v + '//' + (baseN + j);
      if (hasUv) return v + '/' + (baseT + j);
      return String(v);
    };
    const idx = g.indices !== null ? g.indices : null;
    if (idx !== null) {
      for (let i = 0; i < idx.length; i += 3) {
        out += 'f ' + face(idx[i]+1) + ' ' + face(idx[i+1]+1) + ' ' + face(idx[i+2]+1) + '\n';
      }
    } else {
      for (let i = 0; i < g.positionCount; i += 3) {
        out += 'f ' + face(i+1) + ' ' + face(i+2+1) + ' ' + face(i+3+1) + '\n';
      }
    }
    indexVertex += g.positionCount;
    indexVertexUvs += hasUv ? g.positionCount : 0;
    indexNormals += hasNor ? g.positionCount : 0;
  }

  scene.traverse((child) => {
    if (child.isMesh && !child.isInstancedMesh) {
      emitMesh(child.geometry, child.matrixWorld.elements, child.name);
    } else if (child.isInstancedMesh) {
      const count = child.count;
      const m = new THREE.Matrix4();
      for (let i = 0; i < count; i++) {
        child.getMatrixAt(i, m);
        const composed = multiplyMat4(child.matrixWorld.elements, m.elements);
        const label = child.name + '_inst' + i;
        emitMesh(child.geometry, composed, label);
      }
    }
  });

  return out;
}

// CLI entry point.
async function main() {
  const [input, output] = process.argv.slice(2);
  if (!input || !output) {
    console.error('Usage: node export_obj.mjs <input.mjs> <output.obj>');
    process.exit(1);
  }
  const mod = await import(input);
  let createScene = mod.createScene || mod.default;
  if (typeof createScene !== 'function') {
    console.error('Input module must export createScene() or default-export a function.');
    process.exit(1);
  }
  const scene = createScene();
  const obj = exportSceneToOBJ(scene);
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, obj);
  const lines = obj.split('\n').filter(l => l.startsWith('v ')).length;
  const faces = obj.split('\n').filter(l => l.startsWith('f ')).length;
  const objs = obj.split('\n').filter(l => l.startsWith('o ')).length;
  console.log(`Wrote ${output}: ${objs} objects, ${lines} vertices, ${faces} faces`);
}

if (process.argv[1] && import.meta.url === 'file://' + process.argv[1]) {
  main();
}
