import * as THREE from 'three';
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import { dirname } from 'path';

// Coordinate conversion: Y-up (Three.js) -> Z-up (Blender)
// Apply -90 degree rotation about X axis
// R_x(-90): x' = x, y' = z, z' = -y
function convertYUpToZUp(v) {
  return {
    x: v.x,
    y: v.z,
    z: -v.y
  };
}

function convertNormalYUpToZUp(v) {
  return {
    x: v.x,
    y: v.z,
    z: -v.y
  };
}

// Extract geometry data from a BufferGeometry, applying a 4x4 matrix
// Returns { positions: [], normals: [], indices: [] } in Z-up space
function extractGeometry(geo, matrix) {
  const posAttr = geo.getAttribute('position');
  const normAttr = geo.getAttribute('normal');
  const index = geo.getIndex();

  const m = new THREE.Matrix4().copy(matrix);
  const normalMatrix = new THREE.Matrix3().getNormalMatrix(m);

  const positions = [];
  const normals = [];

  const v = new THREE.Vector3();
  const n = new THREE.Vector3();

  for (let i = 0; i < posAttr.count; i++) {
    v.fromBufferAttribute(posAttr, i);
    v.applyMatrix4(m);
    const cv = convertYUpToZUp(v);
    positions.push(cv);

    if (normAttr) {
      n.fromBufferAttribute(normAttr, i);
      n.applyMatrix3(normalMatrix);
      n.normalize();
      const cn = convertNormalYUpToZUp(n);
      normals.push(cn);
    }
  }

  let indices = [];
  if (index) {
    indices = Array.from(index.array);
  } else {
    for (let i = 0; i < posAttr.count; i++) indices.push(i);
  }

  return { positions, normals, indices };
}

// Write OBJ file content with proper 1-based face indices
function writeOBJ(objects, outputPath) {
  let lines = [];
  let vertexOffset = 1;   // 1-based global vertex offset
  let normalOffset = 1;   // 1-based global normal offset

  for (const obj of objects) {
    lines.push(`o ${obj.name}`);
    for (const p of obj.positions) {
      lines.push(`v ${p.x} ${p.y} ${p.z}`);
    }
    for (const n of obj.normals) {
      lines.push(`vn ${n.x} ${n.y} ${n.z}`);
    }
    // Write faces as triangles (OBJ supports triangles and quads; use triangles for safety)
    const idx = obj.indices;
    for (let i = 0; i + 2 < idx.length; i += 3) {
      const a = idx[i] + vertexOffset;
      const b = idx[i + 1] + vertexOffset;
      const c = idx[i + 2] + vertexOffset;
      const na = idx[i] + normalOffset;
      const nb = idx[i + 1] + normalOffset;
      const nc = idx[i + 2] + normalOffset;
      lines.push(`f ${a}//${na} ${b}//${nb} ${c}//${nc}`);
    }
    vertexOffset += obj.positions.length;
    normalOffset += obj.normals.length;
  }

  const content = lines.join('\n') + '\n';
  mkdirSync(dirname(outputPath), { recursive: true });
  writeFileSync(outputPath, content, 'utf-8');
  return content;
}

// Main export function
async function exportSceneToOBJ(sceneModulePath, outputPath) {
  const sceneModule = await import(sceneModulePath);
  const createScene = sceneModule.createScene;
  const scene = createScene();

  // Update world matrices
  scene.updateMatrixWorld(true);

  const objects = [];

  scene.traverse((node) => {
    if (node.isMesh) {
      const geo = node.geometry;
      if (!geo || !geo.getAttribute('position')) return;

      if (node.isInstancedMesh) {
        const count = node.count;
        const instMatrix = new THREE.Matrix4();
        for (let i = 0; i < count; i++) {
          node.getMatrixAt(i, instMatrix);
          const composed = new THREE.Matrix4().multiplyMatrices(node.matrixWorld, instMatrix);
          const data = extractGeometry(geo, composed);
          const name = node.name ? `${node.name}_instance${i}` : `instance_${i}`;
          objects.push({ name, ...data });
        }
      } else {
        const data = extractGeometry(geo, node.matrixWorld);
        const name = node.name || 'mesh';
        objects.push({ name, ...data });
      }
    }
  });

  writeOBJ(objects, outputPath);
  return objects.length;
}

// CLI entry
const args = process.argv.slice(2);
if (args.length >= 2) {
  const scenePath = args[0];
  const outPath = args[1];
  const count = await exportSceneToOBJ(scenePath, outPath);
  console.log(`Exported ${count} objects to ${outPath}`);
} else {
  console.error('Usage: node export_obj.mjs <scene_module.js> <output.obj>');
  process.exit(1);
}
