---
name: evo-threejs-part-mesh-extractor
description: "Parse a Three.js scene file to extract part-level mesh structure. Use when you need to parse a Three.js .js file containing createScene(), find parts (THREE.Group) and their meshes, export individual meshes as OBJ files organized by part, and create merged part OBJ files. Handles world-space transforms, geometry preparation (non-indexed, normals), and OBJ export via Three.js OBJExporter. Part ownership uses the 'nearest named Group ancestor' rule."
---

# Three.js Part Mesh Extractor

Extracts part-level mesh structure from a Three.js scene file and exports OBJ files.

## When to Use

- When a Three.js `.js` file defines a 3D object via `createScene()` and you need to export its parts and meshes as OBJ files.
- When you need to identify which meshes belong to which named `THREE.Group` parts.
- When you need merged OBJ files representing entire parts.

## Workflow

1. Load the Three.js scene module and call `createScene()` to get the root group.
2. Update world matrices recursively (`root.updateMatrixWorld(true)`).
3. For each mesh, find its **nearest named Group ancestor** by walking up the parent chain. This is the mesh's owning part.
4. Collect all unique parts (groups that own at least one mesh).
5. For each part, export each owned mesh to `part_meshes/<part_name>/<mesh_name>.obj`.
6. Merge all meshes owned by a part and export to `links/<part_name>.obj`.
7. Validate the output structure.

## Key Concepts

- **Part ownership (nearest named Group ancestor)**: A mesh belongs to the nearest named `THREE.Group` ancestor in the hierarchy. Walk up the parent chain from the mesh until you reach a Group with a non-empty name. That group is the owning part. If no named group is found before the root, the mesh belongs to the root (and is excluded from part output).
- **World-space transforms**: Geometry is stored in local space. Before export, clone the geometry and apply `mesh.matrixWorld` to get world-space vertices.
- **Geometry preparation**: Convert indexed geometry to non-indexed, compute normals if missing.
- **Merging**: Use `BufferGeometryUtils.mergeGeometries` to combine all meshes in a part into one geometry for the link file.
- **OBJExporter applies matrixWorld**: The OBJExporter's `parse()` method applies `mesh.matrixWorld` to vertices. Since we create a temp mesh with identity matrixWorld, we must bake the world transform into the geometry before wrapping it in the temp mesh.

## Usage (End-to-End)

```javascript
import { extractParts, validateOutput } from '/app/environment/skills/evo-threejs-part-mesh-extractor/scripts/extract.js';

const scenePath = '/root/data/object.js';
const outputDir = '/root/output';

const results = await extractParts(scenePath, outputDir);
console.log('Parts:', results.parts.map(p => `${p.name} (${p.meshCount} meshes)`));

const report = validateOutput(outputDir, results);
if (!report.valid) {
    console.error('Validation failed:', report.errors);
    process.exit(1);
}
console.log('All validations passed.');
```

## Output Structure

```
<outputDir>/
├── part_meshes/
│   ├── <part_name_1>/
│   │   ├── <mesh_name1>.obj
│   │   ├── <mesh_name2>.obj
│   │   └── ...
│   ├── <part_name_2>/
│   │   ├── <mesh_name3>.obj
│   └── ...
└── links/
    ├── <part_name_1>.obj
    ├── <part_name_2>.obj
    └── ...
```

## API Reference

### `loadScene(scenePath)`
Dynamically imports the Three.js module and calls `createScene()`. Returns the root group with updated world matrices.

### `findOwningPart(node, root)`
Finds the nearest named Group ancestor for a node by walking up the parent chain. Returns the owning part group.

### `findPartGroups(root)`
Finds all unique parts by determining the nearest named Group ancestor for every mesh in the scene. Returns array of `THREE.Group`.

### `collectPartMeshes(part, root)`
Collects all meshes whose nearest named Group ancestor is the given part. Returns array of `{mesh, meshName, partName}`.

### `prepareGeometry(mesh)`
Clones mesh geometry, applies world transform, converts to non-indexed, computes normals. Returns prepared `BufferGeometry`.

### `meshToOBJ(mesh)`
Exports a single mesh to OBJ string. Returns OBJ content as string.

### `mergeMeshesToOBJ(meshes, name)`
Merges multiple meshes into a single OBJ string. Returns OBJ content as string.

### `extractParts(scenePath, outputDir)`
Main entry point. Loads scene, finds parts, exports all meshes and links. Returns results object.

### `validateOutput(outputDir, expectedResults)`
Validates the output directory structure. Returns validation report.

## Running Directly

```bash
node /app/environment/skills/evo-threejs-part-mesh-extractor/scripts/extract.js /root/data/object.js /root/output
```

## Important Notes

- Three.js works in Node.js without a DOM/WebGL context for geometry operations.
- Always clone geometry before applying transforms to avoid mutating shared geometry.
- World matrix updates must happen before reading geometry in world space.
- OBJ format uses 1-based indices for vertices, texture coords, and normals.
- The `o` line in OBJ declares the object name (from mesh.name).
- **Part ownership uses the nearest named Group ancestor rule**, not just direct children of root. Nested groups (e.g., cabin groups inside wheel_structure) are separate parts if they contain meshes.
- The OBJExporter applies `mesh.matrixWorld` to vertices internally. When using a temp mesh with identity matrixWorld, the world transform must be baked into the geometry first.
