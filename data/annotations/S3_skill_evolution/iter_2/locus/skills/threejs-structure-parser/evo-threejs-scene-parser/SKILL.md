---
name: evo-threejs-scene-parser
description: "Parse a Three.js scene file (createScene function) to extract part-level structure, individual primitive meshes, and merged part OBJ files. Use when you need to decompose a Three.js 3D object into named parts with world-space geometry exported to OBJ format. Handles THREE.Group hierarchy, world-space transforms, indexed geometry conversion, and geometry merging for composite parts."
---

# Three.js Scene Parser and OBJ Exporter

This skill parses a Three.js scene file containing a `createScene()` function, identifies the part-level structure (named THREE.Group nodes containing meshes), exports each individual mesh to its own OBJ file with world-space transforms applied, and creates merged link OBJ files for each part.

## When to Use

- When given a Three.js `.js` file with a `createScene()` export function
- Need to extract part-level structure (named Groups with mesh descendants)
- Need to export individual meshes as OBJ files in world space
- Need to create merged OBJ files representing entire parts
- Output structure: `part_meshes/<part_name>/<mesh_name>.obj` and `links/<part_name>.obj`

## Prerequisites

- Node.js with Three.js installed (typically in `/root/node_modules/three/`)
- The scene file must use ES module syntax with `import * as THREE from 'three'`
- The scene file must export a `createScene()` function

## Key Concepts

### Part Discovery
A "part" is any named THREE.Group that contains at least one mesh (directly or through nested groups). The root group is excluded if it only contains sub-groups (organizational scaffolding). Each named group with mesh descendants becomes a part directory.

### World-Space Transforms
Three.js stores transforms relative to parent. Before exporting, `root.updateMatrixWorld(true)` must be called to compute all world matrices. Each mesh's geometry is cloned, then `applyMatrix4(mesh.matrixWorld)` transforms vertices to world space. This is critical — without it, positioned/rotated meshes export at the origin.

### Geometry Preparation
1. Clone geometry (never mutate shared geometry)
2. Apply world transform matrix
3. Convert indexed to non-indexed (all parametric geometries are indexed by default)
4. Compute vertex normals if missing

### Merging for Link Files
All prepared geometries within a part are merged using `mergeGeometries(geometries, false)` into a single BufferGeometry, then exported as one OBJ file.

## Usage

### End-to-End Execution

```javascript
import { run, validateOutput } from '/app/environment/skills/evo-threejs-scene-parser/scripts/parse_and_export.mjs';

// Run the full pipeline
const result = await run('/root/data/object.js', '/root/output');
console.log('Parts found:', result.parts);

// Validate the output
const validation = validateOutput('/root/output', result.parts);
if (!validation.valid) {
    console.error('Validation failed:', validation.errors);
    process.exit(1);
}
console.log('All validations passed.');
```

### Individual Functions

```javascript
import { importSceneFile, createScene, updateWorldMatrices, findPartGroups, getAllMeshes, prepareGeometryForExport, exportMeshToOBJ, mergeAndExportToOBJ, sanitizeName } from '/app/environment/skills/evo-threejs-scene-parser/scripts/parse_and_export.mjs';

// Step-by-step usage
const sceneModule = await importSceneFile('/root/data/object.js');
const root = createScene(sceneModule);
updateWorldMatrices(root);

const parts = findPartGroups(root);
for (const part of parts) {
    const meshes = getAllMeshes(part.node);
    for (const mesh of meshes) {
        const geo = prepareGeometryForExport(mesh);
        const exportMesh = new THREE.Mesh(geo);
        exportMesh.name = mesh.name;
        const objStr = exportMeshToOBJ(exportMesh);
        // write objStr to file
    }
}
```

## Output Structure

```
output/
├── part_meshes/
│   ├── <part_name_1>/
│   │   ├── <mesh_name_1>.obj
│   │   ├── <mesh_name_2>.obj
│   │   └── ...
│   ├── <part_name_2>/
│   │   └── ...
│   └── ...
└── links/
    ├── <part_name_1>.obj
    ├── <part_name_2>.obj
    └── ...
```

## OBJ Format

Each OBJ file contains:
- `o <name>` — object name
- `v x y z` — vertex positions in world space
- `vn nx ny nz` — vertex normals
- `f v1//n1 v2//n2 v3//n3` — faces with vertex and normal indices (1-based)

## Important Notes

- The scene file path must be an absolute path for dynamic import to work
- Three.js module paths in the script use absolute paths to `/root/node_modules/three/` — adjust if Three.js is installed elsewhere
- Meshes with empty names get the fallback name 'unnamed'
- The `run()` function is the primary entry point — it handles the full pipeline
- `validateOutput()` checks file existence and basic OBJ content validity
