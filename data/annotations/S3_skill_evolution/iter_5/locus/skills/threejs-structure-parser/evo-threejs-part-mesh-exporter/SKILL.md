---
name: evo-threejs-part-mesh-exporter
description: "Parse a Three.js scene file (ES module with createScene()) to extract part-level structure (THREE.Group parts and their meshes), export each mesh as a world-space OBJ file under part_meshes organized by part and mesh name, and export a merged per-part OBJ under links. Use when the task requires decomposing a Three.js 3D object into individual mesh OBJ files organized by named Group parts."
---

# Three.js Part Mesh Exporter

## Overview

This skill parses a Three.js ES-module scene file that exports a `createScene()` function, traverses the resulting scene graph, identifies part ownership via nearest named Group ancestor, and exports:

1. **Per-mesh OBJ files**: `/output/part_meshes/<part_name>/<mesh_name>.obj` — each mesh's geometry in world space.
2. **Per-part merged OBJ files**: `/output/links/<part_name>.obj` — all meshes in a part merged into a single geometry.

## Key Concepts

- **Part ownership**: A mesh belongs to the nearest named Group ancestor in the parent chain. The root Group (if it has no direct meshes) is excluded as organizational scaffolding.
- **World-space export**: Geometry must be cloned and transformed by `mesh.matrixWorld` (after `updateMatrixWorld(true)` on root) so vertices are in global coordinates.
- **Non-indexed geometry**: Indexed geometry is converted via `toNonIndexed()` for consistent OBJ output.
- **Normals**: Computed if absent via `computeVertexNormals()`.
- **OBJ format**: `o` (object name), `v` (vertices), `vn` (normals), `f v//vn` (faces, 1-based, one normal per vertex).

## Workflow

### 1. Run the end-to-end export

```bash
node /app/environment/skills/evo-threejs-part-mesh-exporter/scripts/run.mjs <scene.js> <outputDir>
```

### 2. Validate the output

```bash
node /app/environment/skills/evo-threejs-part-mesh-exporter/scripts/validate.mjs <outputDir> <scene.js>
```

### 3. Programmatic usage (fresh-agent example)

```javascript
import { run } from '/app/environment/skills/evo-threejs-part-mesh-exporter/scripts/run.mjs';
import { validate } from '/app/environment/skills/evo-threejs-part-mesh-exporter/scripts/validate.mjs';

const scenePath = '/root/data/object.js';
const outputDir = '/root/output';

const report = await run(scenePath, outputDir);
console.log('Export report:', JSON.stringify(report, null, 2));

const result = await validate(outputDir, scenePath);
if (result.errors.length > 0) {
  console.error('Validation errors:', result.errors);
  process.exit(1);
}
console.log('Validation passed:', JSON.stringify(result, null, 2));
```

## Utility Functions (scripts/utils.mjs)

| Function | Purpose |
|---|---|
| `importSceneModule(scenePath)` | Dynamic import of ES module, calls `createScene()`, returns root node |
| `findOwningPartName(node)` | Walks parent chain to nearest named Group, returns name or null |
| `collectMeshes(root)` | `updateMatrixWorld(true)` + traverse, returns `[{mesh, partName}]` |
| `groupByPart(entries)` | Groups mesh entries by part name (Map) |
| `prepareGeometry(mesh)` | Clone → applyMatrix4(matrixWorld) → toNonIndexed → computeVertexNormals |
| `mergeGeos(geos)` | `mergeGeometries(geos, false)` from BufferGeometryUtils |
| `geometryToOBJ(geo, name)` | Serializes non-indexed geometry to OBJ text (v, vn, f v//vn) |
| `sanitizeName(name)` | Replaces filesystem-unsafe chars with `_` |
| `uniqueName(base, used)` | Deduplicates names within a part (appends `_1`, `_2`, …) |

## Invariants Validated

- Every part directory contains exactly as many `.obj` files as meshes in that part.
- Every OBJ has matching vertex/normal counts and face count = vertices/3.
- Merged link OBJ vertex count equals sum of individual mesh vertex counts.
- No unexpected part directories or link files.
- No empty meshes (zero vertices).

## Requirements

- Node.js ≥ 18 (for top-level await and ESM)
- `three` package installed (provides core classes, OBJExporter, BufferGeometryUtils)
- Scene file must be an ES module exporting `createScene()`
