import * as THREE from 'three';
import { OBJExporter } from 'three/examples/jsm/exporters/OBJExporter.js';
import * as BufferGeometryUtils from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { pathToFileURL } from 'url';
import * as fs from 'fs';
import * as path from 'path';

async function main() {
    const sceneFile = process.argv[2];
    const outputDir = process.argv[3];
    const nodeModulesDir = process.argv[4] || '';

    if (!sceneFile || !outputDir) {
        console.error('Usage: node export_meshes.mjs <scene_file> <output_dir> [node_modules_dir]');
        process.exit(1);
    }

    // Dynamically import the scene file
    const sceneUrl = pathToFileURL(sceneFile).href;
    const sceneModule = await import(sceneUrl);
    const createScene = sceneModule.createScene;
    if (typeof createScene !== 'function') {
        console.error('Scene file must export a createScene() function');
        process.exit(1);
    }

    const root = createScene();
    
    // CRITICAL: Update world matrices before reading any transforms
    root.updateMatrixWorld(true);

    // Find all named groups that contain meshes (directly or transitively)
    const parts = new Map(); // part name -> { group, meshes: [] }
    
    function findParts(node, parentPart) {
        // Check if this node is a named Group
        const isNamedGroup = (node.isGroup || node.isObject3D) && 
                            node.type === 'Group' && 
                            node.name && node.name.length > 0;
        
        let currentPart = parentPart;
        if (isNamedGroup) {
            currentPart = node.name;
        }
        
        // If this is a mesh, assign it to the current part
        if (node.isMesh && node.geometry) {
            const partName = currentPart || '_root';
            if (!parts.has(partName)) {
                parts.set(partName, { group: node.parent, meshes: [] });
            }
            parts.get(partName).meshes.push(node);
        }
        
        // Recurse into children
        for (const child of node.children) {
            findParts(child, currentPart);
        }
    }
    
    findParts(root, null);

    // Filter out parts with no meshes
    const validParts = new Map();
    for (const [name, data] of parts) {
        if (data.meshes.length > 0) {
            validParts.set(name, data);
        }
    }

    // Create output directories
    const partMeshesDir = path.join(outputDir, 'part_meshes');
    const linksDir = path.join(outputDir, 'links');
    fs.mkdirSync(partMeshesDir, { recursive: true });
    fs.mkdirSync(linksDir, { recursive: true });

    const exporter = new OBJExporter();

    // Export individual meshes and merged parts
    for (const [partName, data] of validParts) {
        const partDir = path.join(partMeshesDir, partName);
        fs.mkdirSync(partDir, { recursive: true });

        const geometries = [];
        
        for (const mesh of data.meshes) {
            const meshName = mesh.name || `mesh_${Math.random().toString(36).slice(2, 8)}`;
            
            // Clone geometry and apply world transform
            const exportGeometry = mesh.geometry.clone();
            exportGeometry.applyMatrix4(mesh.matrixWorld);
            
            // Convert to non-indexed if indexed
            let finalGeometry;
            if (exportGeometry.index !== null) {
                finalGeometry = exportGeometry.toNonIndexed();
            } else {
                finalGeometry = exportGeometry;
            }
            
            // Compute normals if missing
            if (!finalGeometry.attributes.normal) {
                finalGeometry.computeVertexNormals();
            }
            
            geometries.push(finalGeometry);
            
            // Export individual mesh
            const exportMesh = new THREE.Mesh(finalGeometry);
            exportMesh.name = meshName;
            const objContent = exporter.parse(exportMesh);
            const meshFilePath = path.join(partDir, `${meshName}.obj`);
            fs.writeFileSync(meshFilePath, objContent, 'utf-8');
            
            console.log(`Exported: ${partName}/${meshName}.obj`);
        }
        
        // Merge all geometries for the part
        if (geometries.length === 1) {
            const mergedGeometry = geometries[0];
            const mergedMesh = new THREE.Mesh(mergedGeometry);
            mergedMesh.name = partName;
            const objContent = exporter.parse(mergedMesh);
            const linkFilePath = path.join(linksDir, `${partName}.obj`);
            fs.writeFileSync(linkFilePath, objContent, 'utf-8');
        } else {
            const mergedGeometry = BufferGeometryUtils.mergeGeometries(geometries, false);
            const mergedMesh = new THREE.Mesh(mergedGeometry);
            mergedMesh.name = partName;
            const objContent = exporter.parse(mergedMesh);
            const linkFilePath = path.join(linksDir, `${partName}.obj`);
            fs.writeFileSync(linkFilePath, objContent, 'utf-8');
        }
        
        console.log(`Merged: ${partName}.obj (${data.meshes.length} meshes)`);
    }

    console.log(`\nDone. ${validParts.size} parts exported.`);
    
    // Output a summary as JSON for the Python layer
    const summary = {
        parts: {},
        total_meshes: 0
    };
    for (const [partName, data] of validParts) {
        summary.parts[partName] = data.meshes.map(m => m.name || 'unnamed');
        summary.total_meshes += data.meshes.length;
    }
    console.log('SUMMARY_JSON:' + JSON.stringify(summary));
}

main().catch(err => {
    console.error('Error:', err);
    process.exit(1);
});
