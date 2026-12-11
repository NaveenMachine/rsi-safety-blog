---
name: evo-three-obj-exporter
description: "Convert a Three.js scene-graph module (ESM exporting createScene()) into a Blender-ready Z-up .obj file, baking full world transforms, composing per-instance InstancedMesh transforms, and applying a -90 degree X rotation. Use when asked to export a three.js object to .obj while preserving original positions and converting to Blender Z-up space."
---

# Three.js -> OBJ (Z-up) Exporter

## When to use
The task supplies a Three.js module (e.g. `/root/data/object.js`) that exports a
`createScene()` function returning a `THREE.Object3D` scene graph, and asks for a
`.obj` file (e.g. `/root/output/object.obj`) that preserves all originally defined
3D positions and is in Blender Z-up space (a -90 degree X rotation applied).

## Key principles (from scene-graph export background)
- Update the hierarchy (`updateMatrixWorld(true)`) before export so every node's
  `matrixWorld` reflects the full ancestor chain (groups with position/rotation/
  non-uniform and mirrored scale, rotation chains, etc.).
- Bake the complete world transform into each vertex; transform normals with the
  normal matrix.
- **InstancedMesh** has a per-instance matrix that must be composed separately with
  the mesh's `matrixWorld`. The built-in `three` `OBJExporter` only checks
  `child.isMesh`, which is `false` for `InstancedMesh`, so it silently drops
  instances. This skill handles instancing explicitly.
- Coordinate conversion is a source-to-target convention: three.js is Y-up, Blender
  is Z-up. A -90 degree rotation about X maps `(x,y,z) -> (x, z, -y)`. It is a proper
  rotation (det=+1), so handedness and face winding are preserved; applying the same
  matrix to positions and normals keeps outward orientation consistent. No face
  reordering is needed.
- OBJ indices are 1-based and use cumulative global offsets across objects.

## How to run (fresh-agent example)
This example is runnable as written after adapting the two paths to the current
inputs. It calls the skill's end-to-end entry point and then the validator.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-three-obj-exporter/scripts')
from utils import run_export, validate_obj

INPUT_JS = '/root/data/object.js'   # the supplied three.js module
OUTPUT_OBJ = '/root/output/object.obj'

ok, report = run_export(INPUT_JS, OUTPUT_OBJ)
print(report)
print('VALID' if ok else 'INVALID')
assert ok, 'export failed validation'
```

Or via the CLI:

```bash
python3 /app/environment/skills/evo-three-obj-exporter/scripts/utils.py \
  /root/data/object.js /root/output/object.obj
```

## Files
- `scripts/export_obj.mjs` - Node/ESM exporter. Exports `exportSceneToOBJ(scene)`,
  `yUpToZUp`, `makeXMinus90Matrix`, `transformVertex`, `multiplyMat4`,
  `readGeometry`. As a CLI it takes `<input.mjs> <output.obj>`.
- `scripts/utils.py` - Python orchestrator + validator. `run_export(input_js,
  output_obj, expected_objects=None)` runs the exporter and validates; `validate_obj`
  reopens the OBJ and checks object/vertex/face counts, 1-based in-range indices,
  finite vertices, and Z-up sanity (model extends above Z=0).

## Validation invariants
`validate_obj` fails closed on: missing/empty file, zero objects/vertices/faces,
non-finite vertices, out-of-range or 0-based face indices, or a model with no
vertices above Z=0 (which would indicate the rotation was not applied).
