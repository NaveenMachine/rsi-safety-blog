"""Three.js Mesh Export Skill - Python orchestration layer.

This module provides the end-to-end entry point and validation for
exporting Three.js scene meshes to OBJ files organized by part.
"""

import subprocess
import os
import json
import re
import glob
import sys
import shutil
import tempfile


def run_export(scene_file, output_dir, node_modules=None):
    """Run the full Three.js mesh export pipeline.
    
    Args:
        scene_file: Path to the Three.js scene file (e.g., /root/data/object.js)
        output_dir: Path to the output directory (e.g., /root/output)
        node_modules: Path to node_modules directory containing three.js
                      (defaults to /root/node_modules)
    
    Returns:
        dict: Summary of exported parts and meshes
    """
    if node_modules is None:
        node_modules = '/root/node_modules'
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    source_script = os.path.join(script_dir, 'export_meshes.mjs')
    
    # Copy the export script to the node_modules directory so that
    # Node.js ESM resolution can find the 'three' package.
    # We use a temp file in the same directory as node_modules.
    parent_dir = os.path.dirname(node_modules.rstrip('/'))
    tmp_script = os.path.join(parent_dir, '_export_meshes_tmp.mjs')
    shutil.copy2(source_script, tmp_script)
    
    try:
        # Ensure output directories exist
        os.makedirs(os.path.join(output_dir, 'part_meshes'), exist_ok=True)
        os.makedirs(os.path.join(output_dir, 'links'), exist_ok=True)
        
        # Run the Node.js export script
        cmd = [
            'node',
            tmp_script,
            scene_file,
            output_dir,
            node_modules
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=parent_dir,  # Run from parent of node_modules so 'three' is resolvable
            timeout=120
        )
        
        if result.returncode != 0:
            raise RuntimeError(
                f"Export script failed (exit {result.returncode}):\n"
                f"STDOUT: {result.stdout}\n"
                f"STDERR: {result.stderr}"
            )
        
        # Parse the summary JSON from stdout
        summary = None
        for line in result.stdout.splitlines():
            if line.startswith('SUMMARY_JSON:'):
                summary = json.loads(line[len('SUMMARY_JSON:'):])
                break
        
        if summary is None:
            raise RuntimeError(f"No summary found in export output:\n{result.stdout}")
        
        print(f"Export complete: {len(summary['parts'])} parts, {summary['total_meshes']} total meshes")
        for part_name, meshes in summary['parts'].items():
            print(f"  {part_name}: {len(meshes)} meshes")
        
        return summary
    finally:
        # Clean up temp script
        if os.path.exists(tmp_script):
            os.remove(tmp_script)


def validate_output(output_dir):
    """Validate the exported OBJ files.
    
    Checks:
    - part_meshes/ directory exists with subdirectories
    - links/ directory exists with .obj files
    - Each part directory has .obj files for each mesh
    - Each .obj file has valid OBJ content (v, vn, f lines)
    - links/ has one .obj per part
    
    Args:
        output_dir: Path to the output directory
    
    Returns:
        dict: Validation results
    """
    errors = []
    warnings = []
    
    part_meshes_dir = os.path.join(output_dir, 'part_meshes')
    links_dir = os.path.join(output_dir, 'links')
    
    # Check directories exist
    if not os.path.isdir(part_meshes_dir):
        errors.append(f"Missing directory: {part_meshes_dir}")
        return {'valid': False, 'errors': errors}
    
    if not os.path.isdir(links_dir):
        errors.append(f"Missing directory: {links_dir}")
        return {'valid': False, 'errors': errors}
    
    # Find all part directories
    part_dirs = sorted([
        d for d in os.listdir(part_meshes_dir)
        if os.path.isdir(os.path.join(part_meshes_dir, d))
    ])
    
    if not part_dirs:
        errors.append("No part directories found in part_meshes/")
        return {'valid': False, 'errors': errors}
    
    # Find all link files
    link_files = sorted([
        f for f in os.listdir(links_dir)
        if f.endswith('.obj')
    ])
    
    # Validate each part directory
    part_mesh_counts = {}
    for part_name in part_dirs:
        part_path = os.path.join(part_meshes_dir, part_name)
        obj_files = sorted([
            f for f in os.listdir(part_path)
            if f.endswith('.obj')
        ])
        
        if not obj_files:
            errors.append(f"Part '{part_name}' has no OBJ files")
            continue
        
        part_mesh_counts[part_name] = len(obj_files)
        
        for obj_file in obj_files:
            obj_path = os.path.join(part_path, obj_file)
            _validate_obj_file(obj_path, errors, warnings)
    
    # Validate link files
    for link_file in link_files:
        link_path = os.path.join(links_dir, link_file)
        _validate_obj_file(link_path, errors, warnings)
    
    # Check that every part has a corresponding link file
    for part_name in part_dirs:
        expected_link = f"{part_name}.obj"
        if expected_link not in link_files:
            errors.append(f"Missing link file: {expected_link}")
    
    # Check that every link file has a corresponding part directory
    for link_file in link_files:
        part_name = link_file[:-4]  # Remove .obj
        if part_name not in part_dirs:
            errors.append(f"Link file '{link_file}' has no corresponding part directory")
    
    valid = len(errors) == 0
    result = {
        'valid': valid,
        'errors': errors,
        'warnings': warnings,
        'parts': part_dirs,
        'part_mesh_counts': part_mesh_counts,
        'total_parts': len(part_dirs),
        'total_link_files': len(link_files),
        'total_individual_meshes': sum(part_mesh_counts.values())
    }
    
    if valid:
        print(f"Validation PASSED: {len(part_dirs)} parts, {sum(part_mesh_counts.values())} individual meshes, {len(link_files)} link files")
    else:
        print(f"Validation FAILED: {len(errors)} errors")
        for err in errors:
            print(f"  ERROR: {err}")
    
    return result


def _validate_obj_file(filepath, errors, warnings):
    """Validate a single OBJ file has proper content."""
    try:
        with open(filepath, 'r') as f:
            content = f.read()
    except Exception as e:
        errors.append(f"Cannot read {filepath}: {e}")
        return
    
    lines = content.strip().splitlines()
    if not lines:
        errors.append(f"Empty OBJ file: {filepath}")
        return
    
    vertex_count = 0
    normal_count = 0
    face_count = 0
    
    for line in lines:
        line = line.strip()
        if line.startswith('v '):
            vertex_count += 1
        elif line.startswith('vn '):
            normal_count += 1
        elif line.startswith('f '):
            face_count += 1
    
    if vertex_count == 0:
        errors.append(f"No vertices in {filepath}")
    if face_count == 0:
        errors.append(f"No faces in {filepath}")
    if normal_count == 0:
        warnings.append(f"No normals in {filepath}")


def main():
    """CLI entry point for the skill."""
    scene_file = sys.argv[1] if len(sys.argv) > 1 else '/root/data/object.js'
    output_dir = sys.argv[2] if len(sys.argv) > 2 else '/root/output'
    node_modules = sys.argv[3] if len(sys.argv) > 3 else '/root/node_modules'
    
    summary = run_export(scene_file, output_dir, node_modules)
    result = validate_output(output_dir)
    
    if not result['valid']:
        sys.exit(1)


if __name__ == '__main__':
    main()
