---
name: evo-threejs-to-obj
description: "Convert Three.js scene definitions to Blender-compatible .obj files with proper world-transform baking, instanced mesh handling, and Y-up to Z-up coordinate conversion. Use when exporting Three.js geometry to OBJ format, converting 3D scenes between coordinate systems, or generating simulation-ready 3D assets for Blender import."
---

# Three.js to OBJ Export

Converts Three.js scene definitions (JS modules exporting `createScene()`) into Blender-compatible `.obj` files with Z-up coordinate space.

## Key Concepts

1. **World Transform Baking**: Each object's final position = parent chain × local transform. Use `updateMatrixWorld(true)` then read `matrixWorld`.
2. **Instanced Mesh**: `InstancedMesh` has per-instance matrices. Compose `matrixWorld × instanceMatrix` for each instance.
3. **Coordinate Conversion**: Three.js uses Y-up, Blender OBJ uses Z-up. Apply -90° X-rotation: `(x, y, z) → (x, z, y)` to positions and normals.
4. **Normal Handling**: Use the normal matrix (inverse transpose) of the world matrix for correct normal transformation under non-uniform scaling. Normalize after transformation.
5. **OBJ Format**: 1-based indices, independent v/vt/vn index spaces, `o` for object names, `f v/vt/vn` for faces.

## Usage

```javascript
import { exportSceneToOBJ, validateOBJ } from '/app/environment/skills/evo-threejs-to-obj/scripts/export_obj.js';

// Export
const result = await exportSceneToOBJ('/root/data/object.js', '/root/output/object.obj');
console.log(`Exported ${result.nodeCount} geometry nodes`);

// Validate
const validation = validateOBJ('/root/output/object.obj', {
  expectedObjects: ['base_disc', 'pivot_assembly', 'nameplate', 'arch_band', 'connection_mount', 'globe_map_surface']
});
console.log('Valid:', validation.valid);
console.log('Objects:', validation.objects);
console.log('Bounds:', validation.bounds);
```

## API Reference

### `exportSceneToOBJ(inputPath, outputPath)`
Main entry point. Imports the scene module, bakes world transforms, handles instanced meshes, converts to Z-up, writes OBJ.

### `validateOBJ(objPath, options)`
Validates an OBJ file: checks object presence, index bounds, and reports vertex/face counts and bounding box.

### `yUpToZUp(vector)`
Converts a Y-up vector to Z-up via -90° X-rotation: `(x, y, z) → (x, z, y)`.

### `collectGeometryNodes(scene)`
Traverses scene, returns array of geometry nodes with world matrices. Expands InstancedMesh into per-instance entries.

### `extractGeometry(geometry, worldMatrix)`
Extracts positions, normals, UVs, and indices from a BufferGeometry, applying the world matrix. Uses `applyMatrix4` for positions and `applyMatrix3(normalMatrix)` for normals.

### `writeOBJ(nodes)`
Generates OBJ file content from extracted geometry data. Uses 1-based indices with v/vt/vn format.

## Important Details

- The `createScene()` function must be a named export from the input module.
- Normal transformation uses the normal matrix (inverse transpose) of the world matrix to handle non-uniform scaling correctly.
- Mirrored scales (negative scale components) are handled by the normal matrix computation.
- All geometry is preserved — no decimation or simplification.
- OBJ indices are 1-based and reference position, texture coordinate, and normal arrays independently.
- The `node_modules` symlink in the skill directory enables `three` package resolution.
- Use `Vector3.applyMatrix4(matrix)` NOT `matrix.transformVector(v)` (which doesn't exist in Three.js).
