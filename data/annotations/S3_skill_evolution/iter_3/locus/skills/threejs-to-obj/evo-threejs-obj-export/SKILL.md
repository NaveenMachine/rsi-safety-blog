---
name: evo-threejs-obj-export
description: "Export Three.js scene graphs to Blender-compatible .obj files with Z-up coordinate system. Use when converting Three.js JavaScript code to simulation-ready 3D assets for Blender, or when baking world transforms from a Three.js scene hierarchy into OBJ format. Handles instanced meshes, non-uniform scales, mirrored transforms, and coordinate system conversion."
---

# Three.js to OBJ Export (Z-up for Blender)

Converts a Three.js scene defined in a JavaScript module into a Blender-compatible `.obj` file with Z-up coordinates.

## Key Concepts

1. **World transform baking**: Each mesh's geometry must be transformed by the full world matrix (composition of all ancestor transforms). Call `scene.updateMatrixWorld(true)` before traversal.

2. **Instanced meshes**: `THREE.InstancedMesh` stores per-instance matrices. Each instance's transform must be composed with the mesh's world matrix: `composed = mesh.matrixWorld * instanceMatrix`.

3. **Coordinate conversion (Y-up to Z-up)**: Three.js uses Y-up, Blender uses Z-up. Apply a -90° rotation about the X axis:
   - Position: `x' = x, y' = z, z' = -y`
   - Normal: same rotation applied to the normal direction, then re-normalize
   - Winding order is preserved (rotation is a proper rotation with det=+1)
   - Mirrored (negative-determinant) transforms are handled correctly by the normal matrix (inverse transpose)

4. **OBJ format**: 1-based indices. Faces reference vertices and normals independently. Use `f vi//ni` format (no texture coordinates). Triangles are safest for compatibility.

5. **Normal matrix**: For non-uniform or mirrored scales, normals must be transformed by the inverse-transpose of the 3x3 part of the world matrix, not the world matrix itself. Three.js provides `Matrix3.getNormalMatrix()`.

## Workflow

### Step 1: Run the export

```bash
node /app/environment/skills/evo-threejs-obj-export/scripts/export_obj.mjs <scene_module.js> <output.obj>
```

The scene module must export a `createScene()` function that returns a `THREE.Group` or `THREE.Object3D`.

### Step 2: Verify the output

Check that:
- All expected mesh objects appear as `o` lines
- Vertex count is reasonable (non-zero)
- The file ends with valid face definitions
- Coordinates are in Z-up space (e.g., a cylinder standing on the XZ plane in Y-up should have its axis along Z in the output)

## Python Example (import and call the entry point)

```python
import subprocess
import sys

# Run the export
result = subprocess.run(
    ["node", "/app/environment/skills/evo-threejs-obj-export/scripts/export_obj.mjs",
     "/root/data/object.js", "/root/output/object.obj"],
    capture_output=True, text=True
)
print(result.stdout)
print(result.stderr)

# Validate: check OBJ structure
with open("/root/output/object.obj") as f:
    lines = f.readlines()

v_count = sum(1 for l in lines if l.startswith("v "))
vn_count = sum(1 for l in lines if l.startswith("vn "))
f_count = sum(1 for l in lines if l.startswith("f "))
o_names = [l[2:].strip() for l in lines if l.startswith("o ")]

print(f"Objects: {o_names}")
print(f"Vertices: {v_count}, Normals: {vn_count}, Faces: {f_count}")
assert v_count > 0, "No vertices found"
assert vn_count > 0, "No normals found"
assert f_count > 0, "No faces found"
assert len(o_names) > 0, "No objects found"
print("Validation passed")
```

## Node.js Example (direct import)

```javascript
import { exportSceneToOBJ } from '/app/environment/skills/evo-threejs-obj-export/scripts/export_obj.mjs';

const count = await exportSceneToOBJ('/root/data/object.js', '/root/output/object.obj');
console.log(`Exported ${count} objects`);
```

Note: The script requires the `three` npm package to be resolvable. A symlink to `node_modules` is created in the scripts directory. If running from a different location, ensure `three` is in the Node resolution path.

## Edge Cases Handled

- **InstancedMesh**: Each instance is exported as a separate OBJ object with its per-instance transform composed with the world matrix.
- **Non-uniform scale**: Handled via the normal matrix for correct normal transformation.
- **Mirrored scale (negative determinant)**: The normal matrix (inverse transpose) correctly handles this, preventing flipped normals.
- **Rotation chains**: Multiple nested groups with rotations are composed into a single world matrix.
- **Geometry with/without index**: Both indexed and non-indexed geometries are supported.
- **Missing normals**: If a geometry has no normal attribute, faces are written without normal indices.

## File Structure

```
evo-threejs-obj-export/
├── SKILL.md
└── scripts/
    ├── export_obj.mjs    # Main export script (CLI + importable)
    └── node_modules -> /root/node_modules  # Symlink for three.js resolution
```
