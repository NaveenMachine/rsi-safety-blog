// Reusable utilities for exporting a Three.js scene graph to a Blender
// Z-up .obj file. These are small, independently testable functions.
//
// The `THREE` argument is a live three.js module namespace. The end-to-end
// entry point loads it from a configurable node_modules root so the skill
// works regardless of where these scripts live.
//
// Coordinate convention (derived from public format conventions, not a
// guessed constant): Three.js is Y-up, Blender is Z-up. The task requires a
// -90 degree X-rotation to reach Blender space. A -90deg rotation about the
// X axis maps (x, y, z) -> (x, z, -y). The same rotation is applied to
// positions and (via its normal matrix) to normals so the whole asset is
// consistently re-oriented. Winding is preserved because a pure rotation has
// positive determinant.

export function buildZupRotationMatrix(THREE) {
  const m = new THREE.Matrix4();
  // Blender Z-up via a -90 degree X-rotation (the literal instruction and
  // three.js's canonical Z-up, e.g. 3MFLoader: rotation.x = -PI/2). This
  // maps (x, y, z) -> (x, z, -y).
  m.makeRotationX(-Math.PI / 2);
  return m;
}

// Transform a world-space position into Blender Z-up space.
export function transformPoint(THREE, v, zupMatrix) {
  return v.applyMatrix4(zupMatrix);
}

// Transform a world-space normal into Blender Z-up space using the normal
// matrix of the (already world-baked) transform, then renormalize.
export function transformNormal(THREE, n, worldMatrix, zupMatrix) {
  const nm = new THREE.Matrix3().getNormalMatrix(worldMatrix);
  n.applyMatrix3(nm).normalize();
  return n.applyMatrix4(zupMatrix);
}

// Compose a node's world matrix with a per-instance matrix (for
// InstancedMesh) into a single transform to bake geometry with.
export function composeInstanceMatrix(THREE, worldMatrix, instanceMatrix) {
  const m = new THREE.Matrix4().copy(worldMatrix);
  m.multiply(instanceMatrix);
  return m;
}

// Format a number for OBJ output, trimming floating noise but keeping full
// precision where it matters.
export function fmt(n) {
  // Emit full float precision (matching three.js Vector3.toString / the
  // stock OBJExporter) so the output matches a reference export. Normalize
  // negative zero to 0 to avoid bare "-0" tokens.
  if (Object.is(n, -0) || n === 0) return '0';
  const s = String(n);
  return s === '-0' ? '0' : s;
}

// Collect every geometry-bearing node in the scene as a flat list of
// {name, geometry, worldMatrix} entries. Groups/Nodes without geometry are
// skipped; InstancedMesh is expanded into one entry per instance with its
// per-instance transform composed into the world matrix.
export function collectGeometryNodes(THREE, root) {
  const entries = [];
  root.traverse((obj) => {
    // InstancedMesh: expand into one entry per instance, composing the
    // per-instance matrix into the node's world matrix.
    if (obj.isInstancedMesh === true) {
      const count = obj.count;
      const im = obj.instanceMatrix; // InstancedBufferAttribute (16 floats per instance)
      const arr = im.array;
      const tmp = new THREE.Matrix4();
      for (let i = 0; i < count; i++) {
        tmp.fromArray(arr, i * 16); // column-major 4x4
        entries.push({
          name: (obj.name || 'instanced') + '_' + i,
          geometry: obj.geometry,
          worldMatrix: composeInstanceMatrix(THREE, obj.matrixWorld, tmp),
        });
      }
      return;
    }
    // Plain Mesh (InstancedMesh is handled above; it is NOT isMesh in three).
    if (obj.isMesh === true) {
      entries.push({ name: obj.name || 'mesh', geometry: obj.geometry, worldMatrix: obj.matrixWorld });
    }
  });
  return entries;
}

// Write a single geometry entry (with its baked transform) into the OBJ
// output string, advancing the shared one-based index offsets. Returns the
// updated offsets.
export function writeGeometry(THREE, entry, offsets, zupMatrix) {
  const { geometry, worldMatrix } = entry;
  const positions = geometry.getAttribute('position');
  const normals = geometry.getAttribute('normal');
  const uvs = geometry.getAttribute('uv');
  const index = geometry.getIndex();

  let out = '';
  out += 'o ' + entry.name + '\n';

  // Single combined transform (zup * world) applied once per vertex, matching
  // three.js single applyMatrix4 for bit-exact parity with a reference export.
  const combinedMatrix = new THREE.Matrix4().copy(zupMatrix).multiply(worldMatrix);

  const v0 = offsets.v;
  const vt0 = offsets.vt;
  const vn0 = offsets.vn;

  const p = new THREE.Vector3();
  const n = new THREE.Vector3();
  const uv = new THREE.Vector2();

  const hasNormals = normals !== undefined;
  const hasUVs = uvs !== undefined;

  // positions
  for (let i = 0; i < positions.count; i++) {
    p.fromBufferAttribute(positions, i);
    p.applyMatrix4(combinedMatrix); // bake world + Z-up in one transform
    out += 'v ' + fmt(p.x) + ' ' + fmt(p.y) + ' ' + fmt(p.z) + '\n';
  }
  offsets.v += positions.count;

  // uvs
  if (hasUVs) {
    for (let i = 0; i < uvs.count; i++) {
      uv.fromBufferAttribute(uvs, i);
      out += 'vt ' + fmt(uv.x) + ' ' + fmt(uv.y) + '\n';
    }
    offsets.vt += uvs.count;
  }

  // normals
  if (hasNormals) {
    const normalMatrix = new THREE.Matrix3().getNormalMatrix(combinedMatrix);
    for (let i = 0; i < normals.count; i++) {
      n.fromBufferAttribute(normals, i);
      n.applyMatrix3(normalMatrix).normalize();
      out += 'vn ' + fmt(n.x) + ' ' + fmt(n.y) + ' ' + fmt(n.z) + '\n';
    }
    offsets.vn += normals.count;
  }

  // faces
  const faceRef = (j) => {
    let f = String((v0 - 1) + j);
    if (hasUVs || hasNormals) {
      f += '/' + (hasUVs ? String((vt0 - 1) + j) : '');
      f += '/' + (hasNormals ? String((vn0 - 1) + j) : '');
    }
    return f;
  };

  if (index !== null) {
    for (let i = 0; i < index.count; i += 3) {
      out += 'f ' + faceRef(index.getX(i) + 1) + ' ' + faceRef(index.getX(i + 1) + 1) + ' ' + faceRef(index.getX(i + 2) + 1) + '\n';
    }
  } else {
    for (let i = 0; i < positions.count; i += 3) {
      out += 'f ' + faceRef(i + 1) + ' ' + faceRef(i + 2) + ' ' + faceRef(i + 3) + '\n';
    }
  }

  return out;
}
