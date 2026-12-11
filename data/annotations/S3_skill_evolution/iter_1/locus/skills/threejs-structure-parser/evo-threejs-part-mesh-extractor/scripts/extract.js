import * as THREE from 'file:///root/node_modules/three/build/three.module.js';
import { OBJExporter } from 'file:///root/node_modules/three/examples/jsm/exporters/OBJExporter.js';
import { mergeGeometries } from 'file:///root/node_modules/three/examples/jsm/utils/BufferGeometryUtils.js';
import { pathToFileURL } from 'url';
import { mkdirSync, writeFileSync, existsSync, readFileSync } from 'fs';
import { join } from 'path';

/**
 * Load the scene from a Three.js module file.
 * @param {string} scenePath - Path to the .js file with createScene export
 * @returns {THREE.Group} The root group of the scene
 */
export async function loadScene(scenePath) {
    const url = pathToFileURL(scenePath).href;
    const module = await import(url);
    if (typeof module.createScene !== 'function') {
        throw new Error(`Module at ${scenePath} does not export createScene()`);
    }
    const root = module.createScene();
    root.updateMatrixWorld(true);
    return root;
}

/**
 * Find the nearest named Group ancestor for a node.
 * Walks up the parent chain until reaching a Group with a non-empty name.
 * @param {THREE.Object3D} node - The node to find the part for
 * @param {THREE.Group} root - The scene root
 * @returns {THREE.Group} The nearest named Group ancestor
 */
export function findOwningPart(node, root) {
    let current = node.parent;
    while (current && current !== root) {
        if (current.isGroup && current.name) {
            return current;
        }
        current = current.parent;
    }
    return root;
}

/**
 * Find all part groups: named groups that contain at least one mesh
 * where the group is the nearest named ancestor for at least one mesh.
 * @param {THREE.Group} root - The scene root
 * @returns {THREE.Group[]} Array of part groups
 */
export function findPartGroups(root) {
    const partSet = new Set();
    root.traverse((child) => {
        if (child.isMesh) {
            const part = findOwningPart(child, root);
            if (part !== root) {
                partSet.add(part);
            }
        }
    });
    return Array.from(partSet);
}

/**
 * Collect all meshes whose nearest named Group ancestor is the given part.
 * @param {THREE.Group} part - The part group
 * @param {THREE.Group} root - The scene root
 * @returns {Array<{mesh: THREE.Mesh, meshName: string, partName: string}>}
 */
export function collectPartMeshes(part, root) {
    const meshes = [];
    root.traverse((child) => {
        if (child.isMesh) {
            const owningPart = findOwningPart(child, root);
            if (owningPart === part) {
                const meshName = child.name || 'unnamed_mesh';
                meshes.push({ mesh: child, meshName, partName: part.name });
            }
        }
    });
    return meshes;
}

/**
 * Prepare geometry for export: clone, apply world transform, convert to non-indexed, compute normals.
 * @param {THREE.Mesh} mesh - The mesh to prepare
 * @returns {THREE.BufferGeometry} The prepared geometry in world space
 */
export function prepareGeometry(mesh) {
    let geo = mesh.geometry.clone();
    geo.applyMatrix4(mesh.matrixWorld);
    if (geo.index) {
        geo = geo.toNonIndexed();
    }
    if (!geo.attributes.normal) {
        geo.computeVertexNormals();
    }
    return geo;
}

/**
 * Export a single mesh to OBJ string.
 * @param {THREE.Mesh} mesh - The mesh to export
 * @returns {string} OBJ file content
 */
export function meshToOBJ(mesh) {
    const geo = prepareGeometry(mesh);
    const exporter = new OBJExporter();
    const tempMesh = new THREE.Mesh(geo);
    tempMesh.name = mesh.name || 'unnamed_mesh';
    return exporter.parse(tempMesh);
}

/**
 * Merge multiple meshes into a single OBJ string.
 * @param {THREE.Mesh[]} meshes - Array of meshes to merge
 * @param {string} name - Name for the merged object
 * @returns {string} OBJ file content
 */
export function mergeMeshesToOBJ(meshes, name) {
    const geos = meshes.map((m) => prepareGeometry(m));
    const merged = mergeGeometries(geos, false);
    if (!merged) {
        throw new Error('Failed to merge geometries');
    }
    const exporter = new OBJExporter();
    const tempMesh = new THREE.Mesh(merged);
    tempMesh.name = name;
    return exporter.parse(tempMesh);
}

/**
 * Main extraction function.
 * @param {string} scenePath - Path to the Three.js scene file
 * @param {string} outputDir - Base output directory
 * @returns {object} Results with parts, meshCount
 */
export async function extractParts(scenePath, outputDir) {
    const root = await loadScene(scenePath);
    const parts = findPartGroups(root);

    if (parts.length === 0) {
        throw new Error('No part groups found in scene');
    }

    const partMeshesDir = join(outputDir, 'part_meshes');
    const linksDir = join(outputDir, 'links');
    mkdirSync(partMeshesDir, { recursive: true });
    mkdirSync(linksDir, { recursive: true });

    const results = { parts: [], meshCount: 0 };

    for (const part of parts) {
        const partName = part.name;
        const partDir = join(partMeshesDir, partName);
        mkdirSync(partDir, { recursive: true });

        const partMeshes = collectPartMeshes(part, root);
        const meshList = [];

        for (const { mesh, meshName } of partMeshes) {
            const objContent = meshToOBJ(mesh);
            const objPath = join(partDir, `${meshName}.obj`);
            writeFileSync(objPath, objContent, 'utf-8');
            meshList.push({ name: meshName, path: objPath });
            results.meshCount++;
        }

        // Create merged link OBJ for the part
        const linkObj = mergeMeshesToOBJ(partMeshes.map((m) => m.mesh), partName);
        const linkPath = join(linksDir, `${partName}.obj`);
        writeFileSync(linkPath, linkObj, 'utf-8');

        results.parts.push({
            name: partName,
            meshCount: partMeshes.length,
            meshes: meshList,
            linkPath
        });
    }

    return results;
}

/**
 * Validate the output directory structure.
 * @param {string} outputDir - Base output directory
 * @param {object} expectedResults - Results from extractParts
 * @returns {object} Validation report
 */
export function validateOutput(outputDir, expectedResults) {
    const partMeshesDir = join(outputDir, 'part_meshes');
    const linksDir = join(outputDir, 'links');
    const report = { valid: true, errors: [], warnings: [] };

    if (!existsSync(partMeshesDir)) {
        report.valid = false;
        report.errors.push('part_meshes directory does not exist');
        return report;
    }

    if (!existsSync(linksDir)) {
        report.valid = false;
        report.errors.push('links directory does not exist');
        return report;
    }

    let totalMeshes = 0;

    for (const part of expectedResults.parts) {
        const partDir = join(partMeshesDir, part.name);
        if (!existsSync(partDir)) {
            report.valid = false;
            report.errors.push(`Part directory missing: ${partDir}`);
            continue;
        }

        for (const mesh of part.meshes) {
            if (!existsSync(mesh.path)) {
                report.valid = false;
                report.errors.push(`Mesh file missing: ${mesh.path}`);
                continue;
            }
            const content = readFileSync(mesh.path, 'utf-8');
            const vertexCount = (content.match(/^v /gm) || []).length;
            if (vertexCount === 0) {
                report.valid = false;
                report.errors.push(`Mesh file has no vertices: ${mesh.path}`);
            }
            totalMeshes++;
        }

        if (!existsSync(part.linkPath)) {
            report.valid = false;
            report.errors.push(`Link file missing: ${part.linkPath}`);
            continue;
        }
        const linkContent = readFileSync(part.linkPath, 'utf-8');
        const linkVertices = (linkContent.match(/^v /gm) || []).length;
        if (linkVertices === 0) {
            report.valid = false;
            report.errors.push(`Link file has no vertices: ${part.linkPath}`);
        }
    }

    report.totalMeshes = totalMeshes;
    report.expectedMeshes = expectedResults.meshCount;
    if (totalMeshes !== expectedResults.meshCount) {
        report.valid = false;
        report.errors.push(`Mesh count mismatch: expected ${expectedResults.meshCount}, got ${totalMeshes}`);
    }

    return report;
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
    const scenePath = process.argv[2] || '/root/data/object.js';
    const outputDir = process.argv[3] || '/root/output';
    extractParts(scenePath, outputDir).then((results) => {
        console.log('Extraction complete:');
        console.log(`  Parts: ${results.parts.length}`);
        for (const p of results.parts) {
            console.log(`  ${p.name}: ${p.meshCount} meshes`);
        }
        console.log(`  Total meshes: ${results.meshCount}`);

        const report = validateOutput(outputDir, results);
        console.log(`\nValidation: ${report.valid ? 'PASS' : 'FAIL'}`);
        if (!report.valid) {
            for (const err of report.errors) {
                console.log(`  ERROR: ${err}`);
            }
            process.exit(1);
        }
    }).catch((err) => {
        console.error('Extraction failed:', err);
        process.exit(1);
    });
}
