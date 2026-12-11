// End-to-end entry point: load a Three.js scene factory, bake the full scene
// graph to a Blender Z-up .obj file.
//
// Usage (as an ES module):  node export_obj.mjs <sceneModule> <outObj>
//   <sceneModule> must export a function returning a THREE root object
//   (createScene or default). The scene module imports 'three' itself.
//
// three.js is resolved from a node_modules root so this works regardless of
// where the skill scripts live. Default root is /root/node_modules, override
// with the THREE_NODE_ROOT env var.

import { pathToFileURL } from 'node:url';
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import {
  buildZupRotationMatrix,
  collectGeometryNodes,
  writeGeometry,
} from './obj_export_utils.mjs';

async function loadTHREE() {
  const root = process.env.THREE_NODE_ROOT || '/root/node_modules';
  const url = pathToFileURL(root + '/three/build/three.module.js').href;
  return import(url);
}

async function loadSceneFactory(sceneModulePath) {
  const mod = await import(pathToFileURL(sceneModulePath).href);
  const factory = mod.createScene || mod.default;
  if (typeof factory !== 'function') {
    throw new Error('Scene module does not export createScene() or a default factory function');
  }
  return factory();
}

// Bake the scene and return the OBJ text (Blender Z-up).
export function sceneToOBJText(THREE, root) {
  // Bake every node's world matrix from the full hierarchy.
  root.updateMatrixWorld(true);
  const zup = buildZupRotationMatrix(THREE);
  const entries = collectGeometryNodes(THREE, root);
  const offsets = { v: 1, vt: 1, vn: 1 };
  let out = '# Exported to Blender Z-up space (-90deg X rotation)\n';
  for (const entry of entries) {
    out += writeGeometry(THREE, entry, offsets, zup);
  }
  return out;
}

export async function exportSceneToOBJ(sceneModulePath, outPath) {
  const THREE = await loadTHREE();
  const root = await loadSceneFactory(sceneModulePath);
  const text = sceneToOBJText(THREE, root);
  mkdirSync(dirname(outPath), { recursive: true });
  writeFileSync(outPath, text, 'utf8');
  return text;
}

// CLI
const isMain = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  const [sceneModule, outPath] = process.argv.slice(2);
  if (!sceneModule || !outPath) {
    console.error('Usage: node export_obj.mjs <sceneModule> <outObj>');
    process.exit(1);
  }
  exportSceneToOBJ(sceneModule, outPath).then(() => {
    console.log('Wrote ' + outPath);
  }).catch((e) => { console.error(e); process.exit(1); });
}
