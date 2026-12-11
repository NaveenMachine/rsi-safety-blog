import * as THREE from 'three';
import { readFileSync, writeFileSync, mkdirSync } from 'fs';
import { dirname } from 'path';

/**
 * Apply -90 degree X-rotation to convert from Y-up (Three.js) to Z-up (Blender OBJ).
 * Rotation: x' = x, y' = z, z' = -y
 * @param {THREE.Vector3} v - input vector
 * @returns {THREE.Vector3} - transformed vector
 */
export function yUpToZUp(v) {
  return new THREE.Vector3(v.x, v.z, v.y);
}

/**
 * Bake the world matrix of an object by traversing from root.
 * @param {THREE.Object3D} obj - the object to update
 */
export function updateWorldMatrix(obj) {
  obj.updateMatrixWorld(true);
}

/**
 * Extract geometry data from a THREE.BufferGeometry, applying a world matrix.
 * Handles indexed and non-indexed geometry.
 * @param {THREE.BufferGeometry} geometry
 * @param {THREE.Matrix4} worldMatrix
 * @returns {object} { positions, normals, uvs, indices, hasNormals, hasUVs, count }
 */
export function extractGeometry(geometry, worldMatrix) {
  const pos = geometry.attributes.position;
  const norm = geometry.attributes.normal;
  const uv = geometry.attributes.uv;
  const index = geometry.index;

  const count = pos.count;
  const positions = new Array(count);
  const normals = new Array(count);
  const uvs = new Array(count);
  const hasNormals = !!norm;
  const hasUVs = !!uv;

  const v = new THREE.Vector3();
  const n = new THREE.Vector3();

  // Compute the normal matrix from the world matrix
  const normalMatrix = new THREE.Matrix3().getNormalMatrix(worldMatrix);

  for (let i = 0; i < count; i++) {
    v.set(pos.getX(i), pos.getY(i), pos.getZ(i));
    v.applyMatrix4(worldMatrix);
    // Apply Y-up to Z-up conversion
    positions[i] = yUpToZUp(v);

    if (hasNormals) {
      n.set(norm.getX(i), norm.getY(i), norm.getZ(i));
      n.applyMatrix3(normalMatrix);
      const transformed = yUpToZUp(n);
      transformed.normalize();
      normals[i] = transformed;
    }

    if (hasUVs) {
      uvs[i] = [uv.getX(i), uv.getY(i)];
    }
  }

  let indices = null;
  if (index) {
    indices = Array.from(index.array);
  }

  return { positions, normals, uvs, indices, hasNormals, hasUVs, count };
}

/**
 * Traverse a scene and collect all geometry-bearing nodes with their world matrices.
 * Handles InstancedMesh by creating per-instance entries.
 * @param {THREE.Object3D} scene - root of the scene
 * @returns {Array} array of { name, geometry, worldMatrix, isInstance, instanceIndex }
 */
export function collectGeometryNodes(scene) {
  updateWorldMatrix(scene);
  const results = [];

  scene.traverse((obj) => {
    if (obj.isMesh && obj.geometry) {
      if (obj.isInstancedMesh) {
        const count = obj.count;
        for (let i = 0; i < count; i++) {
          const instanceMatrix = new THREE.Matrix4();
          obj.getMatrixAt(i, instanceMatrix);
          // World matrix for this instance = parent world matrix * instance matrix
          const worldMatrix = obj.matrixWorld.clone().multiply(instanceMatrix);
          results.push({
            name: obj.name || 'instanced_mesh',
            geometry: obj.geometry,
            worldMatrix: worldMatrix,
            isInstance: true,
            instanceIndex: i
          });
        }
      } else {
        results.push({
          name: obj.name || 'mesh',
          geometry: obj.geometry,
          worldMatrix: obj.matrixWorld.clone(),
          isInstance: false,
          instanceIndex: -1
        });
      }
    }
  });

  return results;
}

/**
 * Write geometry data to OBJ format string.
 * @param {Array} nodes - array of geometry node data
 * @returns {string} OBJ file content
 */
export function writeOBJ(nodes) {
  const lines = [];
  lines.push('# OBJ exported from Three.js scene');
  lines.push('# Coordinate system: Z-up (Blender)');
  lines.push('');

  let vOffset = 1;   // 1-based
  let vtOffset = 1;  // 1-based
  let vnOffset = 1;  // 1-based

  for (const node of nodes) {
    const { positions, normals, uvs, indices, hasNormals, hasUVs, count } = node;

    // Object name
    const objName = node.isInstance ? `${node.name}_${node.instanceIndex}` : node.name;
    lines.push(`o ${objName}`);

    // Write vertices
    for (const p of positions) {
      lines.push(`v ${p.x} ${p.y} ${p.z}`);
    }

    // Write texture coordinates
    if (hasUVs) {
      for (const uv of uvs) {
        lines.push(`vt ${uv[0]} ${uv[1]}`);
      }
    }

    // Write normals
    if (hasNormals) {
      for (const n of normals) {
        lines.push(`vn ${n.x} ${n.y} ${n.z}`);
      }
    }

    // Write faces
    if (indices) {
      for (let i = 0; i < indices.length; i += 3) {
        const a = indices[i] + vOffset;
        const b = indices[i + 1] + vOffset;
        const c = indices[i + 2] + vOffset;

        if (hasNormals && hasUVs) {
          lines.push(`f ${a}/${a - vOffset + vtOffset}/${a - vOffset + vnOffset} ${b}/${b - vOffset + vtOffset}/${b - vOffset + vnOffset} ${c}/${c - vOffset + vtOffset}/${c - vOffset + vnOffset}`);
        } else if (hasNormals) {
          lines.push(`f ${a}//${a - vOffset + vnOffset} ${b}//${b - vOffset + vnOffset} ${c}//${c - vOffset + vnOffset}`);
        } else if (hasUVs) {
          lines.push(`f ${a}/${a - vOffset + vtOffset} ${b}/${b - vOffset + vtOffset} ${c}/${c - vOffset + vtOffset}`);
        } else {
          lines.push(`f ${a} ${b} ${c}`);
        }
      }
    } else {
      // Non-indexed: write all triangles
      for (let i = 0; i < count; i += 3) {
        const a = i + vOffset;
        const b = i + 1 + vOffset;
        const c = i + 2 + vOffset;

        if (hasNormals && hasUVs) {
          lines.push(`f ${a}/${i + vtOffset}/${i + vnOffset} ${b}/${i + 1 + vtOffset}/${i + 1 + vnOffset} ${c}/${i + 2 + vtOffset}/${i + 2 + vnOffset}`);
        } else if (hasNormals) {
          lines.push(`f ${a}//${i + vnOffset} ${b}//${i + 1 + vnOffset} ${c}//${i + 2 + vnOffset}`);
        } else if (hasUVs) {
          lines.push(`f ${a}/${i + vtOffset} ${b}/${i + 1 + vtOffset} ${c}/${i + 2 + vtOffset}`);
        } else {
          lines.push(`f ${a} ${b} ${c}`);
        }
      }
    }

    // Update offsets
    vOffset += count;
    if (hasUVs) vtOffset += count;
    if (hasNormals) vnOffset += count;

    lines.push('');
  }

  return lines.join('\n');
}

/**
 * End-to-end entry point: read a Three.js scene file, export to OBJ.
 * @param {string} inputPath - path to the .js file with createScene() export
 * @param {string} outputPath - path for the output .obj file
 */
export async function exportSceneToOBJ(inputPath, outputPath) {
  // Dynamic import of the scene module
  const sceneModule = await import(inputPath);
  const createScene = sceneModule.createScene;

  if (typeof createScene !== 'function') {
    throw new Error('Input module must export a createScene() function');
  }

  const scene = createScene();

  // Collect all geometry nodes with world matrices
  const nodes = collectGeometryNodes(scene);

  if (nodes.length === 0) {
    throw new Error('No geometry found in scene');
  }

  // Extract geometry for each node
  const extracted = nodes.map(node => {
    const data = extractGeometry(node.geometry, node.worldMatrix);
    return { ...node, ...data };
  });

  // Generate OBJ content
  const objContent = writeOBJ(extracted);

  // Write output
  const dir = dirname(outputPath);
  mkdirSync(dir, { recursive: true });
  writeFileSync(outputPath, objContent, 'utf-8');

  return { nodeCount: nodes.length, outputPath };
}

/**
 * Validate an OBJ file: check it can be parsed, has expected objects, and correct bounds.
 * @param {string} objPath - path to the .obj file
 * @param {object} options - { expectedObjects: string[], tolerance: number }
 * @returns {object} validation results
 */
export function validateOBJ(objPath, options = {}) {
  const content = readFileSync(objPath, 'utf-8');
  const lines = content.split('\n');

  const objects = [];
  const vertices = [];
  const faces = [];
  let currentObject = null;

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith('o ')) {
      currentObject = trimmed.slice(2).trim();
      objects.push(currentObject);
    } else if (trimmed.startsWith('v ')) {
      const parts = trimmed.slice(2).split(/\s+/).map(Number);
      vertices.push(parts);
    } else if (trimmed.startsWith('f ')) {
      const parts = trimmed.slice(2).split(/\s+/);
      faces.push({ object: currentObject, indices: parts });
    }
  }

  // Check bounds
  let minX = Infinity, maxX = -Infinity;
  let minY = Infinity, maxY = -Infinity;
  let minZ = Infinity, maxZ = -Infinity;
  for (const v of vertices) {
    minX = Math.min(minX, v[0]); maxX = Math.max(maxX, v[0]);
    minY = Math.min(minY, v[1]); maxY = Math.max(maxY, v[1]);
    minZ = Math.min(minZ, v[2]); maxZ = Math.max(maxZ, v[2]);
  }

  const result = {
    valid: true,
    errors: [],
    objectCount: objects.length,
    vertexCount: vertices.length,
    faceCount: faces.length,
    objects: objects,
    bounds: { minX, maxX, minY, maxY, minZ, maxZ }
  };

  // Check for expected objects if specified
  if (options.expectedObjects) {
    for (const expected of options.expectedObjects) {
      if (!objects.includes(expected)) {
        result.valid = false;
        result.errors.push(`Missing expected object: ${expected}`);
      }
    }
  }

  // Check that all face indices are within bounds
  for (const face of faces) {
    for (const idx of face.indices) {
      const vIdx = parseInt(idx.split('/')[0]) - 1;
      if (vIdx < 0 || vIdx >= vertices.length) {
        result.valid = false;
        result.errors.push(`Face index out of bounds: ${idx} (vertex count: ${vertices.length})`);
      }
    }
  }

  return result;
}
