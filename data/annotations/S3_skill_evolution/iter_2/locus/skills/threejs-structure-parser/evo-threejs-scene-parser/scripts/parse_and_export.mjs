import * as THREE from '/root/node_modules/three/build/three.module.js';
import { OBJExporter } from '/root/node_modules/three/examples/jsm/exporters/OBJExporter.js';
import { mergeGeometries } from '/root/node_modules/three/examples/jsm/utils/BufferGeometryUtils.js';
import { pathToFileURL } from 'url';
import fs from 'fs';
import path from 'path';

/**
 * Dynamically import a Three.js scene file that uses ES module exports.
 * @param {string} sceneFilePath - Absolute path to the .js scene file
 * @returns {Promise<{createScene: Function}>} The imported module
 */
export async function importSceneFile(sceneFilePath) {
    const fileUrl = pathToFileURL(sceneFilePath);
    const module = await import(fileUrl.href);
    if (typeof module.createScene !== 'function') {
        throw new Error(`Scene file at ${sceneFilePath} does not export a createScene() function`);
    }
    return module;
}

/**
 * Create the scene from the imported module.
 * @param {object} sceneModule - The imported module with createScene
 * @returns {THREE.Object3D} The root node of the scene
 */
export function createScene(sceneModule) {
    return sceneModule.createScene();
}

/**
 * Update world matrices recursively for the entire scene tree.
 * @param {THREE.Object3D} root - The root node
 */
export function updateWorldMatrices(root) {
    root.updateMatrixWorld(true);
}

/**
 * Find all named Group nodes that contain at least one mesh (directly or through child groups).
 * These represent the "parts" of the 3D object.
 * @param {THREE.Object3D} root - The root node
 * @returns {Array<{node: THREE.Group, name: string}>} List of part groups
 */
export function findPartGroups(root) {
    const parts = [];
    function collectMeshes(node) {
        let count = 0;
        for (const child of node.children) {
            if (child.isMesh) count++;
            if (child.isGroup || child.isObject3D) {
                count += collectMeshes(child);
            }
        }
        return count;
    }
    function traverse(node) {
        for (const child of node.children) {
            if (child.isGroup && child.name) {
                const meshCount = collectMeshes(child);
                if (meshCount > 0) {
                    parts.push({ node: child, name: child.name });
                }
            }
            traverse(child);
        }
    }
    traverse(root);
    return parts;
}

/**
 * Find all Mesh nodes that are direct children of a given part group.
 * @param {THREE.Group} group - The part group
 * @returns {Array<THREE.Mesh>} Direct mesh children
 */
export function getDirectMeshes(group) {
    const meshes = [];
    for (const child of group.children) {
        if (child.isMesh) {
            meshes.push(child);
        }
    }
    return meshes;
}

/**
 * Find all Mesh nodes anywhere within a part group (recursively).
 * @param {THREE.Group} group - The part group
 * @returns {Array<THREE.Mesh>} All mesh descendants
 */
export function getAllMeshes(group) {
    const meshes = [];
    function traverse(node) {
        for (const child of node.children) {
            if (child.isMesh) {
                meshes.push(child);
            }
            if (child.isGroup || child.isObject3D) {
                traverse(child);
            }
        }
    }
    traverse(group);
    return meshes;
}

/**
 * Prepare geometry for export: clone, apply world transform, convert to non-indexed, compute normals.
 * @param {THREE.Mesh} mesh - The source mesh
 * @returns {THREE.BufferGeometry} Export-ready geometry in world space
 */
export function prepareGeometryForExport(mesh) {
    let geo = mesh.geometry.clone();
    geo.applyMatrix4(mesh.matrixWorld);
    if (geo.index !== null) {
        geo = geo.toNonIndexed();
    }
    if (!geo.attributes.normal) {
        geo.computeVertexNormals();
    }
    return geo;
}

/**
 * Export a single mesh to OBJ format string.
 * @param {THREE.Mesh} mesh - The mesh to export (geometry must be in world space)
 * @returns {string} OBJ file content
 */
export function exportMeshToOBJ(mesh) {
    const exporter = new OBJExporter();
    return exporter.parse(mesh);
}

/**
 * Merge multiple geometries into one and export to OBJ.
 * @param {Array<THREE.BufferGeometry>} geometries - Array of geometries to merge
 * @param {string} objectName - Name for the merged object in OBJ
 * @returns {string} OBJ file content
 */
export function mergeAndExportToOBJ(geometries, objectName) {
    if (geometries.length === 0) {
        return `o ${objectName}\n`;
    }
    if (geometries.length === 1) {
        const mesh = new THREE.Mesh(geometries[0]);
        mesh.name = objectName;
        return exportMeshToOBJ(mesh);
    }
    const merged = mergeGeometries(geometries, false);
    if (!merged) {
        throw new Error('Failed to merge geometries - attribute mismatch');
    }
    const mesh = new THREE.Mesh(merged);
    mesh.name = objectName;
    return exportMeshToOBJ(mesh);
}

/**
 * Sanitize a name for use as a filename.
 * @param {string} name - The original name
 * @returns {string} Sanitized filename-safe name
 */
export function sanitizeName(name) {
    if (!name) return 'unnamed';
    return name.replace(/[^a-zA-Z0-9_\-]/g, '_');
}

/**
 * Main entry point: parse a Three.js scene file and export all part meshes and merged link OBJs.
 * @param {string} sceneFilePath - Path to the Three.js scene file
 * @param {string} outputDir - Output directory (e.g., /root/output)
 */
export async function run(sceneFilePath, outputDir) {
    // Import and create scene
    const sceneModule = await importSceneFile(sceneFilePath);
    const root = createScene(sceneModule);
    updateWorldMatrices(root);

    // Find all part groups
    const parts = findPartGroups(root);

    // Create output directories
    const partMeshesDir = path.join(outputDir, 'part_meshes');
    const linksDir = path.join(outputDir, 'links');
    fs.mkdirSync(partMeshesDir, { recursive: true });
    fs.mkdirSync(linksDir, { recursive: true });

    for (const part of parts) {
        const partName = part.name;
        const partNode = part.node;

        // Create part subdirectory
        const partDir = path.join(partMeshesDir, partName);
        fs.mkdirSync(partDir, { recursive: true });

        // Get all meshes in this part (recursively)
        const allMeshes = getAllMeshes(partNode);

        // Export each individual mesh to its own OBJ file
        const preparedGeometries = [];
        for (const mesh of allMeshes) {
            const meshName = mesh.name || 'unnamed';
            const safeName = sanitizeName(meshName);
            const exportGeo = prepareGeometryForExport(mesh);
            const exportMesh = new THREE.Mesh(exportGeo);
            exportMesh.name = meshName;
            const objContent = exportMeshToOBJ(exportMesh);
            fs.writeFileSync(path.join(partDir, `${safeName}.obj`), objContent, 'utf-8');
            preparedGeometries.push(exportGeo);
        }

        // Create merged link OBJ for the entire part
        const mergedOBJ = mergeAndExportToOBJ(preparedGeometries, partName);
        fs.writeFileSync(path.join(linksDir, `${partName}.obj`), mergedOBJ, 'utf-8');

        console.log(`Part '${partName}': ${allMeshes.length} meshes exported, merged link created`);
    }

    console.log(`\nDone. ${parts.length} parts processed.`);
    return { parts: parts.map(p => p.name), totalParts: parts.length };
}

/**
 * Validate the output: check that all expected files exist and contain valid OBJ content.
 * @param {string} outputDir - Output directory
 * @param {Array<string>} expectedPartNames - Names of expected parts
 */
export function validateOutput(outputDir, expectedPartNames) {
    const partMeshesDir = path.join(outputDir, 'part_meshes');
    const linksDir = path.join(outputDir, 'links');
    const errors = [];

    for (const partName of expectedPartNames) {
        // Check part directory exists
        const partDir = path.join(partMeshesDir, partName);
        if (!fs.existsSync(partDir)) {
            errors.push(`Missing part directory: ${partDir}`);
            continue;
        }

        // Check at least one mesh OBJ exists
        const files = fs.readdirSync(partDir).filter(f => f.endsWith('.obj'));
        if (files.length === 0) {
            errors.push(`No mesh OBJ files in ${partDir}`);
        }

        // Check each mesh OBJ has valid content
        for (const file of files) {
            const content = fs.readFileSync(path.join(partDir, file), 'utf-8');
            if (!content.includes('v ')) {
                errors.push(`Mesh OBJ missing vertices: ${path.join(partDir, file)}`);
            }
            if (!content.includes('f ')) {
                errors.push(`Mesh OBJ missing faces: ${path.join(partDir, file)}`);
            }
        }

        // Check link OBJ exists
        const linkFile = path.join(linksDir, `${partName}.obj`);
        if (!fs.existsSync(linkFile)) {
            errors.push(`Missing link OBJ: ${linkFile}`);
        } else {
            const content = fs.readFileSync(linkFile, 'utf-8');
            if (!content.includes('v ')) {
                errors.push(`Link OBJ missing vertices: ${linkFile}`);
            }
            if (!content.includes('f ')) {
                errors.push(`Link OBJ missing faces: ${linkFile}`);
            }
        }
    }

    if (errors.length > 0) {
        console.error('Validation errors:');
        errors.forEach(e => console.error('  -', e));
        return { valid: false, errors };
    }

    console.log('Validation passed: all files exist with valid OBJ content.');
    return { valid: true, errors: [] };
}
