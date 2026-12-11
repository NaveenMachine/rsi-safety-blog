import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';

/**
 * Load the scene from a three.js module file.
 */
export async function loadScene(modulePath) {
  const mod = await import(modulePath);
  const createFn = mod.createScene || mod.default;
  if (typeof createFn !== 'function') {
    throw new Error('Module must export a createScene() or default function');
  }
  const scene = createFn();
  if (!scene || typeof scene.updateMatrixWorld !== 'function') {
    throw new Error('createScene() must return a THREE.Object3D');
  }
  scene.updateMatrixWorld(true);
  return scene;
}

/**
 * Apply a -90 degree X-rotation to convert from Y-up (three.js) to Z-up (Blender).
 * Returns a wrapper group so the original is not mutated.
 */
export function applyZUpRotation(root) {
  const wrapper = new THREE.Group();
  wrapper.name = 'zup_root';
  wrapper.rotation.x = -Math.PI / 2;
  wrapper.add(root);
  wrapper.updateMatrixWorld(true);
  return wrapper;
}

/**
 * Export a three.js scene to OBJ format string.
 * Handles InstancedMesh by expanding instances into individual meshes before export.
 */
export function exportToOBJ(scene) {
  const expanded = expandInstances(scene);
  const exporter = new OBJExporter();
  return exporter.parse(expanded);
}

/**
 * Expand InstancedMesh objects into individual Mesh objects.
 * Each instance gets its full world-space matrix so the OBJExporter bakes it correctly.
 */
export function expandInstances(scene) {
  // Work on a deep clone to avoid mutating the original
  const clone = scene.clone(true);
  // Update world matrices on the clone
  clone.updateMatrixWorld(true);

  // Collect InstancedMesh objects first, then replace them
  const instances = [];
  clone.traverse((obj) => {
    if (obj.isInstancedMesh) {
      instances.push(obj);
    }
  });

  for (const instMesh of instances) {
    const parent = instMesh.parent;
    if (!parent) continue;
    const idx = parent.children.indexOf(instMesh);
    if (idx === -1) continue;

    const expandedGroup = new THREE.Group();
    expandedGroup.name = instMesh.name;

    for (let i = 0; i < instMesh.count; i++) {
      const instanceMatrix = new THREE.Matrix4();
      instMesh.getMatrixAt(i, instanceMatrix);

      const mesh = new THREE.Mesh(instMesh.geometry, instMesh.material);
      mesh.name = instMesh.name + '_instance_' + i;

      // Set the mesh's matrix directly to the full world-space transform
      // The OBJExporter uses mesh.matrixWorld, so we set matrix and force it
      const worldMatrix = instMesh.matrixWorld.clone().multiply(instanceMatrix);
      mesh.matrix.copy(worldMatrix);
      mesh.matrixAutoUpdate = false; // Prevent updateMatrixWorld from overwriting
      expandedGroup.add(mesh);
    }

    parent.children[idx] = expandedGroup;
  }

  // Final update (should be a no-op for meshes with matrixAutoUpdate=false)
  clone.updateMatrixWorld(true);
  return clone;
}

/**
 * Parse an OBJ file string into a structured representation.
 */
export function parseOBJ(objText) {
  const vertices = [];
  const faces = [];
  const objects = [];

  const lines = objText.split('\n');
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith('v ')) {
      const parts = trimmed.split(/\s+/);
      vertices.push([parseFloat(parts[1]), parseFloat(parts[2]), parseFloat(parts[3])]);
    } else if (trimmed.startsWith('f ')) {
      const parts = trimmed.split(/\s+/);
      const face = [];
      for (let i = 1; i < parts.length; i++) {
        const idx = parseInt(parts[i].split('/')[0], 10);
        face.push(idx);
      }
      faces.push(face);
    } else if (trimmed.startsWith('o ')) {
      objects.push(trimmed.slice(2).trim());
    } else if (trimmed.startsWith('g ')) {
      objects.push(trimmed.slice(2).trim());
    }
  }
  return { vertices, faces, objects };
}

/**
 * Collect all geometry vertices from a three.js scene (world-space).
 * Handles InstancedMesh by composing instance matrices.
 */
export function collectSceneVertices(scene) {
  const allVerts = [];
  scene.traverse((obj) => {
    if (obj.isMesh && obj.geometry) {
      const geom = obj.geometry;
      const posAttr = geom.getAttribute('position');
      if (!posAttr) return;

      if (obj.isInstancedMesh) {
        for (let i = 0; i < obj.count; i++) {
          const instanceMatrix = new THREE.Matrix4();
          obj.getMatrixAt(i, instanceMatrix);
          const worldMatrix = obj.matrixWorld.clone().multiply(instanceMatrix);
          for (let j = 0; j < posAttr.count; j++) {
            const v = new THREE.Vector3(posAttr.getX(j), posAttr.getY(j), posAttr.getZ(j));
            v.applyMatrix4(worldMatrix);
            allVerts.push([v.x, v.y, v.z]);
          }
        }
      } else {
        for (let j = 0; j < posAttr.count; j++) {
          const v = new THREE.Vector3(posAttr.getX(j), posAttr.getY(j), posAttr.getZ(j));
          v.applyMatrix4(obj.matrixWorld);
          allVerts.push([v.x, v.y, v.z]);
        }
      }
    }
  });
  return allVerts;
}

/**
 * Validate the exported OBJ file against the runtime scene.
 */
export function validateOBJ(objText, sceneVertices, tolerance = 0.01) {
  const parsed = parseOBJ(objText);
  const errors = [];

  if (parsed.vertices.length !== sceneVertices.length) {
    errors.push(`Vertex count mismatch: OBJ has ${parsed.vertices.length}, scene has ${sceneVertices.length}`);
  }

  if (parsed.vertices.length > 0 && sceneVertices.length > 0) {
    const objMin = [Infinity, Infinity, Infinity];
    const objMax = [-Infinity, -Infinity, -Infinity];
    for (const v of parsed.vertices) {
      for (let i = 0; i < 3; i++) {
        objMin[i] = Math.min(objMin[i], v[i]);
        objMax[i] = Math.max(objMax[i], v[i]);
      }
    }

    const sceneMin = [Infinity, Infinity, Infinity];
    const sceneMax = [-Infinity, -Infinity, -Infinity];
    for (const v of sceneVertices) {
      for (let i = 0; i < 3; i++) {
        sceneMin[i] = Math.min(sceneMin[i], v[i]);
        sceneMax[i] = Math.max(sceneMax[i], v[i]);
      }
    }

    for (let i = 0; i < 3; i++) {
      if (Math.abs(objMin[i] - sceneMin[i]) > tolerance) {
        errors.push(`Min bound mismatch on axis ${i}: OBJ=${objMin[i].toFixed(4)}, scene=${sceneMin[i].toFixed(4)}`);
      }
      if (Math.abs(objMax[i] - sceneMax[i]) > tolerance) {
        errors.push(`Max bound mismatch on axis ${i}: OBJ=${objMax[i].toFixed(4)}, scene=${sceneMax[i].toFixed(4)}`);
      }
    }
  }

  const n = Math.min(parsed.vertices.length, sceneVertices.length);
  const checks = [0, Math.floor(n / 2), n - 1];
  for (const idx of checks) {
    if (idx < 0 || idx >= n) continue;
    const ov = parsed.vertices[idx];
    const sv = sceneVertices[idx];
    const dist = Math.sqrt((ov[0]-sv[0])**2 + (ov[1]-sv[1])**2 + (ov[2]-sv[2])**2);
    if (dist > tolerance) {
      errors.push(`Vertex ${idx} mismatch: OBJ=(${ov.map(x=>x.toFixed(4)).join(',')}), scene=(${sv.map(x=>x.toFixed(4)).join(',')}), dist=${dist.toFixed(4)}`);
    }
  }

  return { valid: errors.length === 0, errors, vertexCount: parsed.vertices.length, objects: parsed.objects };
}

/**
 * End-to-end entry point: load scene, apply Z-up rotation, export to OBJ file.
 */
export async function runExport(sceneModulePath, outputPath) {
  const fs = await import('fs');
  const path = await import('path');

  const root = await loadScene(sceneModulePath);
  const zupRoot = applyZUpRotation(root);
  const objText = exportToOBJ(zupRoot);

  const dir = path.dirname(outputPath);
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  fs.writeFileSync(outputPath, objText, 'utf-8');

  const sceneVerts = collectSceneVertices(zupRoot);
  const result = validateOBJ(objText, sceneVerts);

  return { outputPath, objText, validation: result };
}
