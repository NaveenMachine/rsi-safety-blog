---
name: evo-threejs-part-exporter
description: "Parse a Three.js scene file, traverse the scene graph to find parts (groups containing meshes), export individual mesh OBJs per part and merged part OBJs. Use when tasked with extracting part-level structure and mesh geometry from a Three.js createScene() file."
---

# Three.js Part Exporter

## Overview

This skill parses a Three.js scene file (containing a `createScene()` function), traverses the scene graph to identify parts (THREE.Group nodes containing one or more meshes), and exports:

1. **Individual mesh OBJs** organized by part: `/root/output/part_meshes/<part_name>/<mesh_name>.obj`
2. **Merged part OBJs** (all meshes of a part merged into one): `/root/output/links/<part_name>.obj`

## Key Concepts

- **Parts** are THREE.Group nodes with non-empty names that contain at least one mesh (directly or via nested groups).
- **World-space transforms**: Before exporting, call `root.updateMatrixWorld(true)` to ensure all `matrixWorld` values are current.
- **Geometry preparation**: Clone geometry → apply `matrixWorld` → convert to non-indexed → compute normals if missing.
- **Merging**: Use `BufferGeometryUtils.mergeGeometries()` to combine all mesh geometries of a part into one.
- **OBJ format**: Uses `v` (vertex), `vn` (normal), `f` (face with `v//vn` references) lines.

## Usage

### End-to-end export (run directly):

```bash
node /app/environment/skills/evo-threejs-part-exporter/scripts/export_scene.mjs /root/data/object.js /root/output
```

### Validation (run after export):

```bash
node /app/environment/skills/evo-threejs-part-exporter/scripts/validate.mjs /root/output
```

### Programmatic usage (import from a script):

```javascript
import { exportScene, validateOutput, findParts, getPartMeshes } from '/app/environment/skills/evo-threejs-part-exporter/scripts/export_scene.mjs';

const result = await exportScene('/root/data/object.js', '/root/output');
console.log(result.parts.map(p => p.name));
validateOutput('/root/output', result);
```

## Script Structure

- `scripts/export_scene.mjs` — Main module with all functions:
  - `loadScene(path)` — Dynamically import scene file, call `createScene()`
  - `findParts(root)` — Find all named groups containing meshes
  - `getPartMeshes(part)` — Recursively collect all meshes under a part
  - `prepareGeometry(mesh)` — Clone, apply world transform, de-index, compute normals
  - `exportMeshToOBJ(mesh)` — Export single mesh to OBJ string
  - `exportPartToOBJ(part)` — Merge all part meshes, export to OBJ string
  - `exportScene(scenePath, outputDir)` — End-to-end orchestration
  - `validateOutput(outputDir, result)` — Verify all expected files exist and are non-empty

- `scripts/validate.mjs` — Standalone validator that checks output directory structure

## Important Details

- The scene file uses ES module `export` syntax, so it must be loaded via dynamic `import()` with a `file://` URL.
- Three.js core classes work in Node.js without DOM/WebGL.
- `OBJExporter` from `three/examples/jsm/exporters/OBJExporter.js` handles the serialization.
- `BufferGeometryUtils.mergeGeometries()` from `three/examples/jsm/utils/BufferGeometryUtils.js` handles merging.
- All exported geometry is in **world space** (transforms baked in).
- Indexed geometries are converted to non-indexed for consistent OBJ output.
