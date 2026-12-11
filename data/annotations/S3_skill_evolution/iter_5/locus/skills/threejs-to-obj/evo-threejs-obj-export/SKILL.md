---
name: evo-threejs-obj-export
description: "Convert a three.js scene module (exporting createScene or default) to a Blender-compatible .obj file in Z-up space. Use when the task requires exporting three.js geometry to OBJ format, applying coordinate system conversion (Y-up to Z-up), or validating OBJ output against the runtime scene. Handles world-matrix baking, InstancedMesh expansion, non-uniform/mirrored transforms, and independent OBJ re-parsing for validation."
---

# Three.js to OBJ Export (Z-up / Blender)

## Overview

This skill converts a three.js scene module to an OBJ file in Blender Z-up space.
It handles the full pipeline: scene loading, coordinate conversion, InstancedMesh expansion, export, and validation.

## Key Concepts

- **Coordinate conversion**: three.js uses Y-up; Blender uses Z-up. A -90 degree X-rotation maps Y-up to Z-up: (x, y, z) -> (x, z, -y). The base of the model (at Y=0 in Y-up) maps to Z=0 in Z-up, and the top (at Y=H) maps to Z=-H.
- **World matrix baking**: OBJ stores world-space positions. The exporter must bake the full hierarchy transform (position, rotation, scale) including non-uniform and mirrored scales.
- **InstancedMesh**: three.js OBJExporter does NOT expand instances. We must manually expand each instance into an individual mesh with its full world-space matrix before export.
- **OBJ format**: 1-based indices, `v` for vertices, `f` for faces, `o` for object names.

## Workflow

1. Load the three.js module and call its scene factory function
2. Wrap the root in a group with -90 deg X rotation (Y-up to Z-up)
3. Update world matrices
4. Expand InstancedMesh objects into individual meshes (set matrix directly, matrixAutoUpdate=false)
5. Export using three's OBJExporter (bakes world matrices)
6. Write to output file
7. Validate by re-parsing the OBJ and comparing vertex count, bounds, and representative vertices

## Usage

```javascript
import { runExport } from '/app/environment/skills/evo-threejs-obj-export/scripts/utils.mjs';

const result = await runExport(
  '/root/data/object.js',
  '/root/output/object.obj'
);

console.log('Valid:', result.validation.valid);
console.log('Vertex count:', result.validation.vertexCount);
console.log('Objects:', result.validation.objects);
if (result.validation.errors.length > 0) {
  console.error('Errors:', result.validation.errors);
  process.exit(1);
}
```

## Individual Functions

```javascript
import { loadScene, applyZUpRotation, exportToOBJ, expandInstances, parseOBJ, collectSceneVertices, validateOBJ } from '/app/environment/skills/evo-threejs-obj-export/scripts/utils.mjs';

// Load a three.js scene module
const root = await loadScene('/root/data/object.js');

// Apply Z-up rotation (returns new wrapper group)
const zupRoot = applyZUpRotation(root);

// Export to OBJ string (handles instance expansion internally)
const objText = exportToOBJ(zupRoot);

// Parse OBJ text back
const parsed = parseOBJ(objText);

// Collect all world-space vertices from scene (handles instances)
const verts = collectSceneVertices(zupRoot);

// Validate OBJ against scene
const result = validateOBJ(objText, verts);
```

## Important Notes

- The -90 degree X-rotation is applied to a WRAPPER group, not the original root, to avoid mutating the input.
- InstancedMesh expansion: each instance becomes a separate mesh with `matrix` set to `parent.matrixWorld * instanceMatrix` and `matrixAutoUpdate = false`. This prevents `updateMatrixWorld` from overwriting the correct transform.
- The OBJExporter from three.js uses `mesh.matrixWorld` to transform vertices. For expanded instances, we set the matrix directly.
- Validation tolerance is 0.01 units by default (OBJ exports use limited decimal precision).
- The script must be run with Node.js (ESM) from a directory where `three` is resolvable (e.g., /root/).
- A symlink to node_modules must exist in the scripts directory for module resolution: `ln -sf /root/node_modules /app/environment/skills/evo-threejs-obj-export/scripts/node_modules`
