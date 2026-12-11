import * as THREE from '/root/node_modules/three/build/three.module.js';
import { OBJExporter } from '/root/node_modules/three/examples/jsm/exporters/OBJExporter.js';
import * as BufferGeometryUtils from '/root/node_modules/three/examples/jsm/utils/BufferGeometryUtils.js';
import { pathToFileURL } from 'url';
import { writeFileSync, mkdirSync, existsSync, readFileSync } from 'fs';
import { join, dirname } from 'path';

/**
 * Dynamically import a Three.js scene module and call its createScene() function.
 * @param {string} sceneFilePath - Absolute path to the .js file
 * @returns {THREE.Object3D} The root node of the scene
 */
export async function loadScene(sceneFilePath) {
    const fileUrl = pathToFileURL(sceneFilePath).href;
    const module = await import(fileUrl);
    const createFn = module.createScene || module.default;
    if (typeof createFn !== 'function') {
        throw new Error(`No createScene() function found in ${sceneFilePath}`);
    }
    return createFn();
}

/**
 * Find all groups that contain at least one mesh (directly or via child groups).
 * These are the "parts" of the object.
 * @param {THREE.Object3D} root - The scene root
 * @returns {THREE.Group[]} Array of part groups
 */
export function findParts(root) {
    const parts = [];
    function countMeshes(obj) {
        let count = 0;
        for (const child of obj.children) {
            if (child.isMesh) count++;
            else if (child.isGroup || child.isObject3D) count += countMeshes(child);
        }
        return count;
    }
    function collectParts(obj) {
        for (const child of obj.children) {
            if (child.isGroup && child.name) {
                const meshCount = countMeshes(child);
                if (meshCount > 0) {
                    parts.push(child);
                }
                // Also check for nested groups with meshes
                collectParts(child);
            }
        }
    }
    collectParts(root);
    return parts;
}

/**
 * Find all meshes belonging to a specific part group (recursively).
 * @param {THREE.Group} part - The part group
 * @returns {THREE.Mesh[]} Array of meshes
 */
export function getPartMeshes(part) {
    const meshes = [];
    function collect(obj) {
        for (const child of obj.children) {
            if (child.isMesh) {
                meshes.push(child);
            } else if (child.isGroup || child.isObject3D) {
                collect(child);
            }
        }
    }
    collect(part);
    return meshes;
}

/**
 * Prepare a mesh's geometry for export: clone, apply world transform,
 * convert to non-indexed, compute normals if missing.
 * @param {THREE.Mesh} mesh - The mesh to prepare
 * @returns {THREE.BufferGeometry} Prepared geometry in world space
 */
export function prepareGeometry(mesh) {
    let geo = mesh.geometry.clone();
    // Apply world transform
    geo.applyMatrix4(mesh.matrixWorld);
    // Convert to non-indexed if indexed
    if (geo.index !== null) {
        geo = geo.toNonIndexed();
    }
    // Compute normals if missing
    if (!geo.attributes.normal) {
        geo.computeVertexNormals();
    }
    return geo;
}

/**
 * Export a single mesh to OBJ format string.
 * @param {THREE.Mesh} mesh - The mesh to export
 * @returns {string} OBJ file content
 */
export function exportMeshToOBJ(mesh) {
    const geo = prepareGeometry(mesh);
    const exportMesh = new THREE.Mesh(geo);
    exportMesh.name = mesh.name || 'unnamed_mesh';
    const exporter = new OBJExporter();
    const objStr = exporter.parse(exportMesh);
    geo.dispose();
    return objStr;
}

/**
 * Merge all meshes of a part into a single geometry and export to OBJ.
 * @param {THREE.Group} part - The part group
 * @returns {string} OBJ file content for the merged part
 */
export function exportPartToOBJ(part) {
    const meshes = getPartMeshes(part);
    const geos = meshes.map(m => prepareGeometry(m));
    let merged;
    if (geos.length === 1) {
        merged = geos[0];
    } else {
        merged = BufferGeometryUtils.mergeGeometries(geos, false);
    }
    if (!merged) {
        throw new Error(`Failed to merge geometries for part: ${part.name}`);
    }
    const exportMesh = new THREE.Mesh(merged);
    exportMesh.name = part.name;
    const exporter = new OBJExporter();
    const objStr = exporter.parse(exportMesh);
    // Cleanup
    geos.forEach(g => g.dispose());
    merged.dispose();
    return objStr;
}

/**
 * Main end-to-end function: load scene, find parts, export all meshes and parts.
 * @param {string} scenePath - Path to the Three.js scene file
 * @param {string} outputDir - Path to the output directory
 */
export async function exportScene(scenePath, outputDir) {
    // Load the scene
    const root = await loadScene(scenePath);
    
    // Update world matrices
    root.updateMatrixWorld(true);
    
    // Find parts
    const parts = findParts(root);
    
    // Create output directories
    const partMeshesDir = join(outputDir, 'part_meshes');
    const linksDir = join(outputDir, 'links');
    mkdirSync(partMeshesDir, { recursive: true });
    mkdirSync(linksDir, { recursive: true });
    
    // Export individual meshes per part
    for (const part of parts) {
        const partDir = join(partMeshesDir, part.name);
        mkdirSync(partDir, { recursive: true });
        
        const meshes = getPartMeshes(part);
        for (const mesh of meshes) {
            const objStr = exportMeshToOBJ(mesh);
            const fileName = `${mesh.name || 'unnamed'}.obj`;
            writeFileSync(join(partDir, fileName), objStr);
        }
    }
    
    // Export merged part OBJs to links
    for (const part of parts) {
        const objStr = exportPartToOBJ(part);
        writeFileSync(join(linksDir, `${part.name}.obj`), objStr);
    }
    
    return { parts, partMeshesDir, linksDir };
}

/**
 * Validate the output: check that expected files exist and are non-empty.
 * @param {string} outputDir - Path to the output directory
 * @param {object} result - Result from exportScene
 */
export function validateOutput(outputDir, result) {
    const { parts } = result;
    const partMeshesDir = join(outputDir, 'part_meshes');
    const linksDir = join(outputDir, 'links');
    
    let errors = [];
    
    // Check part_meshes directories
    for (const part of parts) {
        const partDir = join(partMeshesDir, part.name);
        if (!existsSync(partDir)) {
            errors.push(`Missing part directory: ${part.name}`);
            continue;
        }
        const meshes = getPartMeshes(part);
        for (const mesh of meshes) {
            const f = join(partDir, `${mesh.name || 'unnamed'}.obj`);
            if (!existsSync(f)) {
                errors.push(`Missing mesh file: ${f}`);
            } else {
                const content = readFileSync(f);
                if (content.length === 0) {
                    errors.push(`Empty mesh file: ${f}`);
                }
            }
        }
    }
    
    // Check links files
    for (const part of parts) {
        const f = join(linksDir, `${part.name}.obj`);
        if (!existsSync(f)) {
            errors.push(`Missing link file: ${f}`);
        } else {
            const content = readFileSync(f);
            if (content.length === 0) {
                errors.push(`Empty link file: ${f}`);
            }
        }
    }
    
    if (errors.length > 0) {
        throw new Error(`Validation failed:\n${errors.join('\n')}`);
    }
    
    console.log(`Validation passed: ${parts.length} parts, all mesh and link files present.`);
}

// Allow direct execution
if (process.argv[1] && process.argv[1].endsWith('export_scene.mjs')) {
    const scenePath = process.argv[2] || '/root/data/object.js';
    const outputDir = process.argv[3] || '/root/output';
    
    exportScene(scenePath, outputDir)
        .then(result => {
            console.log(`Exported ${result.parts.length} parts:`);
            result.parts.forEach(p => console.log(`  - ${p.name} (${getPartMeshes(p).length} meshes)`));
            validateOutput(outputDir, result);
        })
        .catch(err => {
            console.error('Error:', err);
            process.exit(1);
        });
}
