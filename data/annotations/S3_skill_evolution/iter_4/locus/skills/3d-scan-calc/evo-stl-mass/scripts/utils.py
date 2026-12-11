"""Utility functions for STL mass calculation from binary STL files with Material IDs.

Functions are independent and testable:
- parse_binary_stl: Parse a binary STL file into triangle records
- find_connected_components: Find connected components via vertex sharing
- compute_volume: Compute enclosed volume via signed tetrahedral sum
- lookup_density: Look up density from a material density table
- calculate_mass: Compute mass = volume * density
- run: End-to-end entry point
- validate_report: Validate the output report
"""

import struct
import json
import re
from collections import defaultdict, deque
import os


def parse_binary_stl(filepath):
    """Parse a binary STL file.
    
    Args:
        filepath: Path to binary STL file.
        
    Returns:
        List of triangle dicts with keys: 'normal', 'v1', 'v2', 'v3', 'mat_id'.
    """
    with open(filepath, 'rb') as f:
        data = f.read()
    
    if len(data) < 84:
        raise ValueError(f"File too small for binary STL: {len(data)} bytes")
    
    tri_count = struct.unpack('<I', data[80:84])[0]
    expected_size = 84 + tri_count * 50
    if len(data) != expected_size:
        raise ValueError(f"File size mismatch: expected {expected_size}, got {len(data)}")
    
    triangles = []
    for i in range(tri_count):
        offset = 84 + i * 50
        nx, ny, nz = struct.unpack('<3f', data[offset:offset+12])
        v1 = struct.unpack('<3f', data[offset+12:offset+24])
        v2 = struct.unpack('<3f', data[offset+24:offset+36])
        v3 = struct.unpack('<3f', data[offset+36:offset+48])
        attr = struct.unpack('<H', data[offset+48:offset+50])[0]
        triangles.append({
            'normal': (nx, ny, nz),
            'v1': v1,
            'v2': v2,
            'v3': v3,
            'mat_id': attr
        })
    
    return triangles


def find_connected_components(triangles, tolerance=0.01):
    """Find connected components in a triangle mesh using vertex sharing.
    
    Vertices within `tolerance` distance are considered the same vertex.
    Two triangles are connected if they share at least one vertex.
    
    Args:
        triangles: List of triangle dicts from parse_binary_stl.
        tolerance: Distance threshold for vertex matching.
        
    Returns:
        List of sets of triangle indices, one per connected component.
    """
    n = len(triangles)
    if n == 0:
        return []
    
    # Collect all unique vertices and assign cluster IDs
    all_verts = []
    for tri in triangles:
        for vkey in ('v1', 'v2', 'v3'):
            all_verts.append(tri[vkey])
    
    # Cluster vertices using simple linear scan (fine for small meshes)
    clusters = []
    cluster_assign = []
    for v in all_verts:
        found = False
        for ci, c in enumerate(clusters):
            dx = v[0] - c[0]
            dy = v[1] - c[1]
            dz = v[2] - c[2]
            if (dx*dx + dy*dy + dz*dz) ** 0.5 < tolerance:
                cluster_assign.append(ci)
                found = True
                break
        if not found:
            clusters.append(v)
            cluster_assign.append(len(clusters) - 1)
    
    # Build vertex-to-triangle adjacency
    tri_verts = []
    vi = 0
    for ti in range(n):
        tv = []
        for _ in range(3):
            tv.append(cluster_assign[vi])
            vi += 1
        tri_verts.append(tv)
    
    adj = defaultdict(set)
    for ti in range(n):
        for v in tri_verts[ti]:
            adj[v].add(ti)
    
    # BFS to find connected components
    visited = set()
    components = []
    for start in range(n):
        if start in visited:
            continue
        comp = set()
        queue = deque([start])
        while queue:
            t = queue.popleft()
            if t in visited:
                continue
            visited.add(t)
            comp.add(t)
            for v in tri_verts[t]:
                for neighbor in adj[v]:
                    if neighbor not in visited:
                        queue.append(neighbor)
        components.append(comp)
    
    return components


def compute_volume(triangles, triangle_indices):
    """Compute enclosed volume of a triangle mesh using signed tetrahedral sum.
    
    Volume = (1/6) * sum over triangles of (v1 . (v2 x v3))
    
    Args:
        triangles: List of triangle dicts.
        triangle_indices: Set or list of triangle indices to include.
        
    Returns:
        Absolute volume as a float.
    """
    volume_sum = 0.0
    for ti in triangle_indices:
        tri = triangles[ti]
        v1 = tri['v1']
        v2 = tri['v2']
        v3 = tri['v3']
        # Cross product v2 x v3
        cx = v2[1]*v3[2] - v2[2]*v3[1]
        cy = v2[2]*v3[0] - v2[0]*v3[2]
        cz = v2[0]*v3[1] - v2[1]*v3[0]
        # Dot product v1 . (v2 x v3)
        dot = v1[0]*cx + v1[1]*cy + v1[2]*cz
        volume_sum += dot / 6.0
    
    return abs(volume_sum)


def check_watertightness(triangles, triangle_indices):
    """Check if a set of triangles forms a watertight (closed) surface.
    
    Each edge should be shared by exactly 2 triangles.
    
    Args:
        triangles: List of triangle dicts.
        triangle_indices: Set or list of triangle indices.
        
    Returns:
        Tuple (is_watertight, edge_count, non_shared_count).
    """
    edge_count = defaultdict(int)
    for ti in triangle_indices:
        tri = triangles[ti]
        verts = [tri['v1'], tri['v2'], tri['v3']]
        for i in range(3):
            e1 = verts[i]
            e2 = verts[(i+1) % 3]
            # Normalize edge direction
            if (e1[0], e1[1], e1[2]) <= (e2[0], e2[1], e2[2]):
                edge = (e1, e2)
            else:
                edge = (e2, e1)
            edge_count[edge] += 1
    
    non_shared = sum(1 for c in edge_count.values() if c != 2)
    is_watertight = (non_shared == 0)
    return is_watertight, len(edge_count), non_shared


def parse_density_table(filepath):
    """Parse a material density table from a Markdown file.
    
    Expects a Markdown table with columns: Material ID, Material Name, Density (g/cm³), Description.
    
    Args:
        filepath: Path to the Markdown density table file.
        
    Returns:
        Dict mapping material_id (int) to density (float).
    """
    with open(filepath, 'r') as f:
        content = f.read()
    
    density_map = {}
    # Match table rows: | **ID** | Name | Density | Description |
    pattern = r'\|\s*\*\*(\d+)\*\*\s*\|[^|]+\|\s*([\d.]+)\s*\|'
    for match in re.finditer(pattern, content):
        mat_id = int(match.group(1))
        density = float(match.group(2))
        density_map[mat_id] = density
    
    if not density_map:
        raise ValueError(f"No density entries found in {filepath}")
    
    return density_map


def lookup_density(density_map, material_id):
    """Look up density for a material ID.
    
    Args:
        density_map: Dict from parse_density_table.
        material_id: Integer material ID.
        
    Returns:
        Density as float.
    """
    if material_id not in density_map:
        raise ValueError(f"Material ID {material_id} not found in density table. Available: {list(density_map.keys())}")
    return density_map[material_id]


def calculate_mass(volume, density):
    """Calculate mass from volume and density.
    
    Args:
        volume: Volume in cm³.
        density: Density in g/cm³.
        
    Returns:
        Mass in grams.
    """
    return volume * density


def run(stl_path, density_table_path, output_path):
    """End-to-end entry point: parse STL, find largest component, compute mass, write report.
    
    Args:
        stl_path: Path to binary STL file.
        density_table_path: Path to Markdown density table.
        output_path: Path to write JSON report.
        
    Returns:
        Dict with 'main_part_mass' and 'material_id'.
    """
    # Step 1: Parse STL
    triangles = parse_binary_stl(stl_path)
    
    # Step 2: Find connected components
    components = find_connected_components(triangles)
    
    # Step 3: Find largest component by triangle count
    largest_comp = max(components, key=len)
    
    # Step 4: Determine material ID from the largest component
    mat_counts = defaultdict(int)
    for ti in largest_comp:
        mat_counts[triangles[ti]['mat_id']] += 1
    # Use the most common material ID in the component
    material_id = max(mat_counts, key=mat_counts.get)
    
    # Step 5: Compute volume
    volume = compute_volume(triangles, largest_comp)
    
    # Step 6: Check watertightness (diagnostic)
    is_wt, edge_count, non_shared = check_watertightness(triangles, largest_comp)
    
    # Step 7: Look up density
    density_map = parse_density_table(density_table_path)
    density = lookup_density(density_map, material_id)
    
    # Step 8: Calculate mass
    mass = calculate_mass(volume, density)
    
    # Step 9: Write report
    result = {
        "main_part_mass": round(float(mass), 2),
        "material_id": int(material_id)
    }
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)
    
    return result


def validate_report(report_path, stl_path, density_table_path):
    """Validate the output report by independently recomputing.
    
    Args:
        report_path: Path to the JSON report to validate.
        stl_path: Path to the original STL file.
        density_table_path: Path to the density table.
        
    Returns:
        True if valid, raises ValueError otherwise.
    """
    with open(report_path, 'r') as f:
        report = json.load(f)
    
    # Check required keys
    if 'main_part_mass' not in report:
        raise ValueError("Report missing 'main_part_mass'")
    if 'material_id' not in report:
        raise ValueError("Report missing 'material_id'")
    
    # Recompute independently
    triangles = parse_binary_stl(stl_path)
    components = find_connected_components(triangles)
    largest_comp = max(components, key=len)
    
    mat_counts = defaultdict(int)
    for ti in largest_comp:
        mat_counts[triangles[ti]['mat_id']] += 1
    material_id = max(mat_counts, key=mat_counts.get)
    
    volume = compute_volume(triangles, largest_comp)
    density_map = parse_density_table(density_table_path)
    density = lookup_density(density_map, material_id)
    expected_mass = volume * density
    
    # Check material ID matches
    if report['material_id'] != material_id:
        raise ValueError(f"Material ID mismatch: report={report['material_id']}, expected={material_id}")
    
    # Check mass within 0.1% accuracy
    if abs(report['main_part_mass'] - expected_mass) / expected_mass > 0.001:
        raise ValueError(
            f"Mass mismatch: report={report['main_part_mass']}, expected={expected_mass:.4f}, "
            f"error={abs(report['main_part_mass'] - expected_mass)/expected_mass*100:.4f}%"
        )
    
    return True
