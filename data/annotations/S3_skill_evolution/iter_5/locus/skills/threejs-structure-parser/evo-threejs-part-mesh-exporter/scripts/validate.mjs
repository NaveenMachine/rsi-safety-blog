// Validator: reopens exported OBJ files and checks instruction-level invariants.
// Usage: node validate.mjs <outputDir> <scene.js>
import fs from 'node:fs';
import path from 'node:path';
import { importSceneModule, collectMeshes, groupByPart } from './utils.mjs';

function parseOBJ(filePath) {
  const text = fs.readFileSync(filePath, 'utf8');
  const lines = text.split('\n');
  const obj = { objects: [], v: 0, vn: 0, f: 0, objectNames: [] };
  for (const line of lines) {
    const t = line.trim();
    if (t.startsWith('o ')) {
      obj.objectNames.push(t.slice(2));
    } else if (t.startsWith('v ')) {
      obj.v++;
    } else if (t.startsWith('vn ')) {
      obj.vn++;
    } else if (t.startsWith('f ')) {
      const refs = t.slice(2).split(/\s+/);
      if (refs.length !== 3) throw new Error(`Bad face line in ${filePath}: ${line}`);
      obj.f++;
    }
  }
  return obj;
}

export async function validate(outputDir, scenePath) {
  const errors = [];
  const root = await importSceneModule(scenePath);
  const entries = collectMeshes(root);
  const parts = groupByPart(entries);

  const partMeshDir = path.join(outputDir, 'part_meshes');
  const linksDir = path.join(outputDir, 'links');

  if (!fs.existsSync(partMeshDir)) errors.push('Missing part_meshes/ directory');
  if (!fs.existsSync(linksDir)) errors.push('Missing links/ directory');

  for (const [partName, meshEntries] of parts) {
    const partDir = path.join(partMeshDir, partName);
    if (!fs.existsSync(partDir)) {
      errors.push(`Missing part dir: ${partDir}`);
      continue;
    }
    // Check each expected mesh file exists and is valid
    const files = fs.readdirSync(partDir).filter((f) => f.endsWith('.obj'));
    if (files.length !== meshEntries.length) {
      errors.push(`Part ${partName}: expected ${meshEntries.length} mesh OBJs, found ${files.length}`);
    }
    let totalVerts = 0;
    for (const file of files) {
      const parsed = parseOBJ(path.join(partDir, file));
      if (parsed.v === 0) errors.push(`Empty mesh OBJ: ${file}`);
      if (parsed.vn !== parsed.v) errors.push(`Normal/vertex mismatch in ${file}: vn=${parsed.vn} v=${parsed.v}`);
      if (parsed.f !== Math.floor(parsed.v / 3)) errors.push(`Face/vertex mismatch in ${file}: f=${parsed.f} v=${parsed.v}`);
      totalVerts += parsed.v;
    }

    // Check merged link file
    const linkFile = path.join(linksDir, `${partName}.obj`);
    if (!fs.existsSync(linkFile)) {
      errors.push(`Missing link file: ${linkFile}`);
    } else {
      const parsed = parseOBJ(linkFile);
      if (parsed.v === 0) errors.push(`Empty link OBJ: ${partName}.obj`);
      if (parsed.vn !== parsed.v) errors.push(`Link normal/vertex mismatch: ${partName}.obj`);
      if (parsed.f !== Math.floor(parsed.v / 3)) errors.push(`Link face/vertex mismatch: ${partName}.obj`);
      if (parsed.v !== totalVerts) {
        errors.push(`Link ${partName}.obj vertex count ${parsed.v} != sum of mesh vertices ${totalVerts}`);
      }
    }
  }

  // Check no extra part dirs or link files
  const actualPartDirs = fs.existsSync(partMeshDir) ? fs.readdirSync(partMeshDir).filter((f) => fs.statSync(path.join(partMeshDir, f)).isDirectory()) : [];
  for (const d of actualPartDirs) {
    if (!parts.has(d)) errors.push(`Unexpected part dir: ${d}`);
  }
  const actualLinks = fs.existsSync(linksDir) ? fs.readdirSync(linksDir).filter((f) => f.endsWith('.obj')) : [];
  for (const l of actualLinks) {
    if (!parts.has(l.replace('.obj', ''))) errors.push(`Unexpected link file: ${l}`);
  }

  return { errors, partCount: parts.size, totalMeshes: entries.length };
}

// CLI entry
if (process.argv[1] && process.argv[1].endsWith('validate.mjs')) {
  const [outputDir, scenePath] = process.argv.slice(2);
  if (!outputDir || !scenePath) {
    console.error('Usage: node validate.mjs <outputDir> <scene.js>');
    process.exit(1);
  }
  const result = await validate(outputDir, scenePath);
  console.log(JSON.stringify(result, null, 2));
  if (result.errors.length > 0) process.exit(1);
}
