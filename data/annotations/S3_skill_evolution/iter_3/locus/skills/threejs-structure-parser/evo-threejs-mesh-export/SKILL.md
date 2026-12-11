---
name: evo-threejs-mesh-export
description: "Parse a Three.js scene file to extract part-level mesh structure and export individual meshes and merged part OBJ files. Use when given a Three.js .js file with a createScene() function and asked to export meshes organized by named group parts."
---

# Three.js Mesh Export Skill

This skill parses a Three.js scene file (containing a `createScene()` export) and exports:
1. **Individual meshes** as OBJ files organized under `/root/output/part_meshes/<part_name>/<mesh_name>.obj`
2. **Merged part OBJ files** as `/root/output/links/<part_name>.obj` (all meshes in a part merged into one)

## Key Concepts

- **Part ownership**: A mesh belongs to the nearest named Group ancestor (walking up the parent chain).
- **World-space export**: Geometry must be cloned and transformed by `mesh.matrixWorld` before export.
- **Matrix update**: Must call `root.updateMatrixWorld(true)` before reading any world transforms.
- **Indexed geometry**: Convert to non-indexed form before export for consistency.
- **Merged parts**: Use `BufferGeometryUtils.mergeGeometries()` to combine all meshes in a part into one OBJ.

## Workflow

1. Import the Three.js scene file dynamically (it uses ES module exports).
2. Call `createScene()` to get the root Group.
3. Call `root.updateMatrixWorld(true)` to ensure all world matrices are current.
4. Traverse the scene graph to find all named Groups that contain meshes (directly or via child groups).
5. For each part, export each mesh individually to `part_meshes/<part_name>/<mesh_name>.obj`.
6. For each part, merge all meshes into a single geometry and export to `links/<part_name>.obj`.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-threejs-mesh-export/scripts')
from utils import run_export, validate_output

# Run the full export pipeline
run_export(
    scene_file='/root/data/object.js',
    output_dir='/root/output',
    node_modules='/root/node_modules'
)

# Validate the output
validate_output('/root/output')
```

## Architecture

- `scripts/utils.py` — Python orchestration layer that calls Node.js
- `scripts/export_meshes.mjs` — Node.js script that does the actual Three.js work

The Python layer handles file I/O orchestration and validation. The Node.js layer handles Three.js scene graph traversal and OBJ export using OBJExporter and BufferGeometryUtils.

## Important Details

- The scene file must use ES module `export function createScene()`. It is loaded via dynamic `import()` with a `file://` URL.
- Three.js must be resolvable from the script location (use `node_modules` path parameter).
- Mesh names are used as OBJ filenames. Empty names get fallback identifiers.
- Groups with no meshes (directly or transitively) are excluded from output.
- The root group is excluded if it only contains sub-groups (no direct or transitive mesh ownership beyond its named sub-groups).
