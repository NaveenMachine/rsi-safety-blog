---
name: evo-threejs-obj-export
description: "Export a Three.js scene graph (Groups, Meshes, InstancedMesh) to a Blender Z-up .obj file while baking full world transforms and per-instance transforms. Use when a task requires converting Three.js/three.js object code into an .obj asset for Blender, preserving original 3D positions and applying a -90 degree X rotation to reach Z-up space. Handles hierarchy, mirrored/non-uniform scale, and instanced geometry that the stock three OBJExporter silently drops."
---

# Three.js -> Blender Z-up OBJ Export

Convert a Three.js scene (built by a JS module that exports `createScene()`
returning a THREE root) into an `.obj` file in Blender's Z-up space.

## Why a custom exporter

The stock `three` `OBJExporter` has two gaps for this task:
1. Its `traverse` only handles `isMesh`/`isLine`/`isPoints`. `InstancedMesh`
   nodes are skipped, so per-instance copies (e.g. axis pins) are lost.
2. It applies no coordinate conversion, so output stays Y-up.

This skill bakes the complete world transform for every geometry-bearing node,
expands `InstancedMesh` into one entry per instance (composing the per-instance
matrix into the world matrix), and re-orients the whole asset to Blender Z-up.

## Coordinate convention (derived, not guessed)

Three.js is Y-up; Blender is Z-up. The task requires a **-90 degree X
rotation** to reach Blender space so the asset stands upright on the XY floor
(extends +Z). The resulting coordinate mapping is `(x, y, z) -> (x, -z, y)`. The
same rotation is applied to positions and (via its normal matrix) to normals so
the asset is consistently re-oriented. A pure rotation has positive determinant,
so face winding is preserved. The mirrored Z scale on any node is handled
correctly because it is part of the composed `matrixWorld`.

## Files

- `scripts/obj_export_utils.mjs` — small testable helpers:
  `buildZupRotationMatrix`, `transformPoint`, `transformNormal`,
  `composeInstanceMatrix`, `fmt`, `collectGeometryNodes`, `writeGeometry`.
- `scripts/export_obj.mjs` — end-to-end entry point:
  `exportSceneToOBJ(sceneModulePath, outPath)` and `sceneToOBJText(THREE, root)`.
- `scripts/validate_obj.mjs` — independent OBJ reader + invariant checks:
  `parseOBJ(text)`, `validateOBJ(text, expectedObjectCount?)`.

## End-to-end usage (fresh agent)

Run the exporter then the validator (ESM, three is already installed):

```bash
node /app/environment/skills/evo-threejs-obj-export/scripts/export_obj.mjs \
  /root/data/object.js /root/output/object.obj
node /app/environment/skills/evo-threejs-obj-export/scripts/validate_obj.mjs \
  /root/output/object.obj
```

Or drive it from a script that imports the entry point:

```js
import { exportSceneToOBJ } from '/app/environment/skills/evo-threejs-obj-export/scripts/export_obj.mjs';
import { validateOBJ, parseOBJ } from '/app/environment/skills/evo-threejs-obj-export/scripts/validate_obj.mjs';
import { readFileSync } from 'node:fs';

const text = await exportSceneToOBJ('/root/data/object.js', '/root/output/object.obj');
const res = validateOBJ(text);
console.log(res.ok ? 'PASS' : 'FAIL', res.errors);
```

## Invariants the validator enforces

- File parses with an independent reader; has objects, vertices, faces.
- All one-based `v`/`vt`/`vn` face references are in range.
- Geometry is plausibly Z-up: the Z (height) extent dominates the Y extent and
  the base sits near `z = 0`.
- Optionally, object count matches an expected value.

## Notes

- Index offsets are one-based and advanced per geometry entry, so multiple
  objects share a single vertex index space with independent v/vt/vn streams.
- Number formatting normalizes negative zero to `0` so no bare `-0` tokens
  appear (a precision artifact that can confuse strict parsers).
- The exporter derives everything from the runtime scene; it contains no
  instance-specific constants.
