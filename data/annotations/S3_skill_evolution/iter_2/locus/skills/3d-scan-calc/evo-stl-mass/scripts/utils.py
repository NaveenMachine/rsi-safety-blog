"""Utility functions for binary STL mass calculation.

Functions are small and independently testable.
The end-to-end entry point is `run_mass_report`.
"""
import struct
import json
import re
import math
from collections import defaultdict, Counter


def parse_binary_stl(path):
    """Parse a binary STL file.

    Returns a list of dicts: {'vertices': [(x,y,z),...], 'material_id': int}
    Each triangle record is 50 bytes: 12 (normal) + 36 (3 vertices) + 2 (attribute).
    The 2-byte attribute field is interpreted as Material ID per task spec.
    """
    with open(path, 'rb') as f:
        data = f.read()
    count = struct.unpack('<I', data[80:84])[0]
    tris = []
    for i in range(count):
        off = 84 + i * 50
        # normal (12 bytes) - skip, we recompute if needed
        verts = []
        for k in range(3):
            x, y, z = struct.unpack('<3f', data[off + 12 + k * 12: off + 24 + k * 12])
            verts.append((x, y, z))
        attr = struct.unpack('<H', data[off + 48: off + 50])[0]
        tris.append({'vertices': verts, 'material_id': attr})
    return tris


def compute_tetrahedral_volume(tris):
    """Compute signed volume via divergence theorem (signed tetrahedral sum).

    For a closed oriented triangle surface, volume = sum over triangles of
    det(v1, v2, v3) / 6. Returns signed volume (positive for outward winding).
    """
    vol = 0.0
    for tri in tris:
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = tri['vertices']
        vol += (x1 * (y2 * z3 - y3 * z2)
                - x2 * (y1 * z3 - y3 * z1)
                + x3 * (y1 * z2 - y2 * z1)) / 6.0
    return vol


def build_connectivity(tris, tolerance=None):
    """Build connected components from triangle vertices using spatial hashing.

    Two triangles are connected if any of their vertices are within `tolerance`
    of each other. Tolerance defaults to 1e-4 * bounding-box scale.

    Returns list of lists of triangle indices, one per component.
    """
    all_pts = [p for tri in tris for p in tri['vertices']]
    xmin = min(p[0] for p in all_pts)
    xmax = max(p[0] for p in all_pts)
    ymin = min(p[1] for p in all_pts)
    ymax = max(p[1] for p in all_pts)
    zmin = min(p[2] for p in all_pts)
    zmax = max(p[2] for p in all_pts)
    scale = max(xmax - xmin, ymax - ymin, zmax - zmin)
    if tolerance is None:
        tolerance = scale * 1e-4

    n = len(tris)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    # Spatial grid: map grid cell -> list of (tri_idx, vertex)
    def grid_key(p):
        return (math.floor(p[0] / tolerance),
                math.floor(p[1] / tolerance),
                math.floor(p[2] / tolerance))

    grid = defaultdict(list)
    for ti, tri in enumerate(tris):
        for p in tri['vertices']:
            grid[grid_key(p)].append((ti, p))

    # Connect triangles whose vertices fall in the same or adjacent grid cells
    # and are within tolerance distance.
    for gk, items in grid.items():
        for i in range(len(items)):
            ti1, p1 = items[i]
            for j in range(i + 1, len(items)):
                ti2, p2 = items[j]
                if ti1 == ti2:
                    continue
                d2 = (p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2 + (p1[2] - p2[2]) ** 2
                if d2 <= tolerance * tolerance * 4:  # generous radius
                    union(ti1, ti2)

    # Also connect via exact shared vertex keys (robust for watertight meshes)
    exact_map = defaultdict(list)
    for ti, tri in enumerate(tris):
        for p in tri['vertices']:
            exact_map[(round(p[0] / tolerance), round(p[1] / tolerance), round(p[2] / tolerance))].append(ti)
    for k, tlist in exact_map.items():
        for j in range(1, len(tlist)):
            union(tlist[0], tlist[j])

    comp = defaultdict(list)
    for ti in range(n):
        comp[find(ti)].append(ti)
    return list(comp.values())


def find_largest_component(tris, tolerance=None):
    """Find the largest connected component by triangle count.

    Returns the list of triangle indices for the largest component.
    """
    components = build_connectivity(tris, tolerance)
    if not components:
        return []
    largest = max(components, key=len)
    return largest


def parse_density_table(path):
    """Parse the material density table markdown file.

    Returns dict: {material_id: density}.
    """
    with open(path, 'r') as f:
        text = f.read()
    densities = {}
    # Match table rows like: | **1** | Generic Debris | 0.10 | ... |
    for line in text.splitlines():
        if not line.strip().startswith('|'):
            continue
        # Extract material ID (first cell, may be bold)
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 3:
            continue
        id_cell = cells[0].replace('**', '').strip()
        if not id_cell.isdigit():
            continue
        mid = int(id_cell)
        # Density is in the 3rd cell
        dens_cell = cells[2].strip()
        try:
            density = float(dens_cell)
        except ValueError:
            continue
        densities[mid] = density
    return densities


def get_component_material(tris, indices):
    """Determine the dominant material ID for a set of triangle indices.

    Returns the most common material ID among the given triangles.
    """
    mat_counts = Counter(tris[i]['material_id'] for i in indices)
    if not mat_counts:
        return None
    # Return the most common material ID
    return mat_counts.most_common(1)[0][0]


def run_mass_report(stl_path, density_table_path, output_path, tolerance=None):
    """End-to-end: parse STL, find largest component, compute mass, write JSON.

    Args:
        stl_path: path to binary STL file
        density_table_path: path to material density table markdown
        output_path: path to write the JSON result
        tolerance: optional vertex connectivity tolerance

    Returns:
        dict with 'main_part_mass' and 'material_id'
    """
    tris = parse_binary_stl(stl_path)
    largest = find_largest_component(tris, tolerance)
    if not largest:
        raise ValueError("No triangles found in STL")

    # Compute volume of the largest component
    comp_tris = [tris[i] for i in largest]
    signed_vol = compute_tetrahedral_volume(comp_tris)
    volume = abs(signed_vol)

    # Get material ID
    mat_id = get_component_material(tris, largest)

    # Look up density
    densities = parse_density_table(density_table_path)
    if mat_id not in densities:
        raise ValueError(f"Material ID {mat_id} not found in density table")
    density = densities[mat_id]

    mass = volume * density

    result = {
        "main_part_mass": round(mass, 2),
        "material_id": mat_id
    }

    with open(output_path, 'w') as f:
        json.dump(result, f, indent=1)

    return result


def validate_report(report_path, stl_path, density_table_path, tolerance=None):
    """Validate the output report by recomputing from scratch.

    Checks:
    - File exists and is valid JSON
    - Has required keys
    - Mass is within 0.1% of recomputed value
    - Material ID matches
    """
    with open(report_path, 'r') as f:
        report = json.load(f)

    assert 'main_part_mass' in report, "Missing main_part_mass"
    assert 'material_id' in report, "Missing material_id"

    # Recompute
    tris = parse_binary_stl(stl_path)
    largest = find_largest_component(tris, tolerance)
    comp_tris = [tris[i] for i in largest]
    signed_vol = compute_tetrahedral_volume(comp_tris)
    volume = abs(signed_vol)
    mat_id = get_component_material(tris, largest)
    densities = parse_density_table(density_table_path)
    density = densities[mat_id]
    expected_mass = volume * density

    # Check material ID
    assert report['material_id'] == mat_id, \
        f"Material ID mismatch: {report['material_id']} vs {mat_id}"

    # Check mass within 0.1%
    reported_mass = report['main_part_mass']
    rel_err = abs(reported_mass - expected_mass) / expected_mass
    assert rel_err < 0.001, \
        f"Mass error {rel_err:.6f} exceeds 0.1%: reported={reported_mass}, expected={expected_mass}"

    return True
