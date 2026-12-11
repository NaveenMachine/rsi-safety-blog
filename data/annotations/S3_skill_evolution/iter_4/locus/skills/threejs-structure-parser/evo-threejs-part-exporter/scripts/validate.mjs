import { existsSync, readFileSync, readdirSync } from 'fs';
import { join } from 'path';

/**
 * Validate the output directory structure.
 * @param {string} outputDir - Path to the output directory
 */
export function validateOutputDir(outputDir) {
    const partMeshesDir = join(outputDir, 'part_meshes');
    const linksDir = join(outputDir, 'links');
    
    let errors = [];
    
    if (!existsSync(partMeshesDir)) {
        errors.push(`Missing directory: ${partMeshesDir}`);
    } else {
        const partDirs = readdirSync(partMeshesDir, { withFileTypes: true })
            .filter(d => d.isDirectory());
        if (partDirs.length === 0) {
            errors.push('No part directories found in part_meshes/');
        }
        for (const pd of partDirs) {
            const files = readdirSync(join(partMeshesDir, pd.name)).filter(f => f.endsWith('.obj'));
            if (files.length === 0) {
                errors.push(`Part ${pd.name} has no .obj files`);
            }
            for (const f of files) {
                const content = readFileSync(join(partMeshesDir, pd.name, f), 'utf-8');
                if (!content.includes('v ')) {
                    errors.push(`File ${pd.name}/${f} has no vertex data`);
                }
                if (!content.includes('f ')) {
                    errors.push(`File ${pd.name}/${f} has no face data`);
                }
            }
        }
    }
    
    if (!existsSync(linksDir)) {
        errors.push(`Missing directory: ${linksDir}`);
    } else {
        const linkFiles = readdirSync(linksDir).filter(f => f.endsWith('.obj'));
        if (linkFiles.length === 0) {
            errors.push('No .obj files in links/');
        }
        for (const f of linkFiles) {
            const content = readFileSync(join(linksDir, f), 'utf-8');
            if (!content.includes('v ')) {
                errors.push(`Link file ${f} has no vertex data`);
            }
            if (!content.includes('f ')) {
                errors.push(`Link file ${f} has no face data`);
            }
        }
    }
    
    if (errors.length > 0) {
        console.error('Validation FAILED:');
        errors.forEach(e => console.error(`  - ${e}`));
        process.exit(1);
    }
    
    console.log('Validation PASSED: All output files have valid OBJ content.');
}

// Allow direct execution
if (process.argv[1] && process.argv[1].endsWith('validate.mjs')) {
    const outputDir = process.argv[2] || '/root/output';
    validateOutputDir(outputDir);
}
