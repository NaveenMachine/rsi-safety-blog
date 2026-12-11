// End-to-end entry point: parse a Three.js scene file and export part-level meshes.
// Usage: node run.mjs <scene.js> <outputDir>
import fs from 'node:fs';
import path from 'node:path';
import {
  importSceneModule, collectMeshes, groupByPart,
  prepareGeometry, mergeGeos, geometryToOBJ, sanitizeName, uniqueName,
} from './utils.mjs';

export async function run(scenePath, outputDir) {
  const root = await importSceneModule(scenePath);
  const entries = collectMeshes(root);
  const parts = groupByPart(entries);

  const partMeshDir = path.join(outputDir, 'part_meshes');
  const linksDir = path.join(outputDir, 'links');
  fs.mkdirSync(partMeshDir, { recursive: true });
  fs.mkdirSync(linksDir, { recursive: true });

  const report = { parts: {} };

  for (const [partName, meshEntries] of parts) {
    const partDir = path.join(partMeshDir, sanitizeName(partName));
    fs.mkdirSync(partDir, { recursive: true });

    const usedNames = new Set();
    const preparedGeos = [];
    const meshReport = [];

    for (const { mesh } of meshEntries) {
      const baseName = sanitizeName(mesh.name || 'unnamed_mesh');
      const finalName = uniqueName(baseName, usedNames);
      const geo = prepareGeometry(mesh);
      preparedGeos.push(geo);
      const objText = geometryToOBJ(geo, finalName);
      fs.writeFileSync(path.join(partDir, `${finalName}.obj`), objText);
      meshReport.push({ name: finalName, vertices: geo.attributes.position.count });
    }

    // Merged per-part OBJ for links/
    const merged = mergeGeos(preparedGeos);
    const mergedText = geometryToOBJ(merged, sanitizeName(partName));
    fs.writeFileSync(path.join(linksDir, `${sanitizeName(partName)}.obj`), mergedText);

    report.parts[partName] = {
      meshCount: meshEntries.length,
      meshes: meshReport,
      mergedVertices: merged.attributes.position.count,
    };
  }

  return report;
}

// CLI entry
if (process.argv[1] && process.argv[1].endsWith('run.mjs')) {
  const [scenePath, outputDir] = process.argv.slice(2);
  if (!scenePath || !outputDir) {
    console.error('Usage: node run.mjs <scene.js> <outputDir>');
    process.exit(1);
  }
  const report = await run(scenePath, outputDir);
  console.log(JSON.stringify(report, null, 2));
}
