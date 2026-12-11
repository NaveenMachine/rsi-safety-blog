"""
Utility functions for parsing binary STL files, finding connected components,
computing volumes, and calculating part mass.
"""
import struct
import json
import re
from collections import defaultdict


def parse_binary_stl(filepath):
    """Parse a binary STL file.
    
    Returns a list of triangle records:
    [(normal, v1, v2, v3, material_id), ...]
    where normal, v1, v2, v3 are tuples of 3 floats,
    and material_id is the 2-byte attribute byte count.
    """
    with open(filepath, 'rb') as f:
        data = f.read()
    
    if len(data) < 84:
        raise ValueError(f"File too small for binary STL: {len(data)} bytes")
    
    num_tris = struct.unpack('<I', data[80:84])[0]
    expected_size = 84 + num_tris * 50
    if len(data) != expected_size:
        raise ValueError(f"Size mismatch: expected {expected_size}, got {len(data)}")
    
    triangles = []
    off = 84
    for i in range(num_tris):
        normal = struct.unpack('<3f', data[off:off+12])
        v1 = struct.unpack('<3f', data[off+12:off+24])
        v2 = struct.unpack('<3f', data[off+24:off+36])
        v3 = struct.unpack('<3f', data[off+36:off+48])
        material_id = struct.unpack('<H', data[off+48:off+50])[0]
        triangles.append((normal, v1, v2, v3, material_id))
        off += 50
    
    return triangles


def build_vertex_index(triangles):
    """Build a mapping from vertex coordinates to indices.
    
    Returns (vert_map, tri_vert_indices) where:
    - vert_map: dict mapping vertex tuple -> index
    - tri_vert_indices: list of lists of vertex indices per triangle
    """
    vert_map = {}
    vert_index = 0
    for t in triangles:
        for v in [t[1], t[2], t[3]]:
            if v not in vert_map:
                vert_map[v] = vert_index
                vert_index += 1
    
    tri_vert_indices = []
    for t in triangles:
        vi = [vert_map[v] for v in [t[1], t[2], t[3]]]
        tri_vert_indices.append(vi)
    
    return vert_map, tri_vert_indices


def find_connected_components(triangles, tol=1e-4):
    """Find connected components of triangles using vertex sharing.
    
    Two triangles are connected if they share a vertex (within tolerance).
    Uses Union-Find for efficiency.
    
    Returns a list of lists of triangle indices, one per component.
    """
    n = len(triangles)
    if n == 0:
        return []
    
    parent = list(range(n))
    rank = [0] * n
    
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1
    
    # Map vertices to triangles that use them
    # Use rounded keys for tolerance-based matching
    vert_to_tris = defaultdict(list)
    for ti, t in enumerate(triangles):
        for v in [t[1], t[2], t[3]]:
            key = (round(v[0], 4), round(v[1], 4), round(v[2], 4))
            vert_to_tris[key].append(ti)
    
    for key, tris in vert_to_tris.items():
        for i in range(1, len(tris)):
            union(tris[0], tris[i])
    
    # Group by root
    components = defaultdict(list)
    for ti in range(n):
        components[find(ti)].append(ti)
    
    return list(components.values())


def compute_signed_volume(triangles, tri_indices):
    """Compute the signed volume enclosed by a set of triangles
    using the tetrahedral divergence theorem.
    
    Volume = sum over triangles of det(v1, v2, v3) / 6
    
    Returns the absolute volume (positive).
    """
    vol = 0.0
    for ti in tri_indices:
        _, v1, v2, v3, _ = triangles[ti]
        det = (v1[0] * (v2[1] * v3[2] - v2[2] * v3[1]) -
               v1[1] * (v2[0] * v3[2] - v2[2] * v3[0]) +
               v1[2] * (v2[0] * v3[1] - v2[1] * v3[0]))
        vol += det / 6.0
    return abs(vol)


def get_dominant_material(triangles, tri_indices):
    """Get the dominant material ID for a set of triangles.
    
    Returns the material ID that appears most frequently.
    """
    mat_counts = defaultdict(int)
    for ti in tri_indices:
        mat_counts[triangles[ti][4]] += 1
    return max(mat_counts, key=mat_counts.get)


def parse_density_table(filepath):
    """Parse a markdown density table.
    
    Returns a dict mapping material_id (int) -> density (float).
    """
    densities = {}
    with open(filepath, 'r') as f:
        content = f.read()
    
    # Match table rows: | **ID** | Name | Density | Description |
    pattern = r'\|\s*\*\*(\d+)\*\*\s*\|[^|]+\|\s*([\d.]+)\s*\|'
    for match in re.finditer(pattern, content):
        mat_id = int(match.group(1))
        density = float(match.group(2))
        densities[mat_id] = density
    
    return densities


def mm3_to_cm3(volume_mm3):
    """Convert volume from mm^3 to cm^3."""
    return volume_mm3 / 1000.0


def calculate_mass(volume_mm3, density):
    """Calculate mass from volume in mm^3 and density in g/cm^3.
    
    Returns mass in grams.
    """
    volume_cm3 = mm3_to_cm3(volume_mm3)
    return volume_cm3 * density


def find_largest_component(triangles):
    """Find the largest connected component by volume.
    
    Returns (tri_indices, volume_mm3, material_id) for the largest component.
    """
    components = find_connected_components(triangles)
    
    best = None
    best_vol = -1
    for comp in components:
        vol = compute_signed_volume(triangles, comp)
        if vol > best_vol:
            best_vol = vol
            best = comp
    
    if best is None:
        raise ValueError("No components found")
    
    mat_id = get_dominant_material(triangles, best)
    return best, best_vol, mat_id


def run_end_to_end(stl_path, density_table_path, output_path):
    """End-to-end: parse STL, find largest component, compute mass, write report.
    
    Args:
        stl_path: Path to binary STL file
        density_table_path: Path to markdown density table
        output_path: Path to write JSON mass report
    
    Returns:
        dict with 'main_part_mass' and 'material_id'
    """
    # Parse STL
    triangles = parse_binary_stl(stl_path)
    
    # Find largest connected component
    tri_indices, volume_mm3, material_id = find_largest_component(triangles)
    
    # Parse density table
    densities = parse_density_table(density_table_path)
    if material_id not in densities:
        raise ValueError(f"Material ID {material_id} not found in density table")
    density = densities[material_id]
    
    # Calculate mass
    mass = calculate_mass(volume_mm3, density)
    
    # Write report
    report = {
        "main_part_mass": round(mass, 2),
        "material_id": material_id
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=1)
    
    return report


def validate_report(report_path, stl_path, density_table_path):
    """Validate the mass report by independently recomputing.
    
    Reopens the report and the source files, recomputes the mass,
    and checks that the values match within tolerance.
    
    Returns True if valid, raises AssertionError otherwise.
    """
    with open(report_path, 'r') as f:
        report = json.load(f)
    
    # Recompute independently
    triangles = parse_binary_stl(stl_path)
    tri_indices, volume_mm3, material_id = find_largest_component(triangles)
    densities = parse_density_table(density_table_path)
    density = densities[material_id]
    expected_mass = calculate_mass(volume_mm3, density)
    
    # Check material ID
    assert report['material_id'] == material_id, \
        f"Material ID mismatch: report={report['material_id']}, expected={material_id}"
    
    # Check mass within 0.1%
    reported_mass = report['main_part_mass']
    tolerance = 0.001 * expected_mass
    assert abs(reported_mass - expected_mass) <= tolerance, \
        f"Mass mismatch: report={reported_mass}, expected={expected_mass}, diff={abs(reported_mass - expected_mass)}"
    
    return True
