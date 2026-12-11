"""
Utility functions for STL mass calculation.

Provides small, independently testable functions for:
- Binary STL parsing
- Vertex connectivity (union-find) with tolerance-based snapping
- Signed tetrahedral volume computation
- Material density table parsing
- End-to-end orchestration and validation
"""

import struct
import json
import re
import math
from collections import defaultdict


def parse_binary_stl(filepath):
    """Parse a binary STL file.

    Returns a list of triangle dicts, each with:
      - 'normal': (x, y, z) tuple
      - 'v1', 'v2', 'v3': (x, y, z) tuples
      - 'material_id': int (from the 2-byte attribute field)
    """
    with open(filepath, 'rb') as f:
        data = f.read()

    if len(data) < 84:
        raise ValueError(f"File too small for binary STL: {len(data)} bytes")

    tri_count = struct.unpack('<I', data[80:84])[0]
    expected_size = 84 + tri_count * 50
    if len(data) != expected_size:
        raise ValueError(
            f"File size mismatch: expected {expected_size}, got {len(data)}"
        )

    triangles = []
    for i in range(tri_count):
        off = 84 + i * 50
        normal = struct.unpack('<3f', data[off:off + 12])
        v1 = struct.unpack('<3f', data[off + 12:off + 24])
        v2 = struct.unpack('<3f', data[off + 24:off + 36])
        v3 = struct.unpack('<3f', data[off + 36:off + 48])
        attr = struct.unpack('<H', data[off + 48:off + 50])[0]
        triangles.append({
            'normal': normal,
            'v1': v1,
            'v2': v2,
            'v3': v3,
            'material_id': attr,
        })
    return triangles


def build_connectivity(triangles, tolerance=1e-4):
    """Build vertex connectivity using union-find with tolerance-based snapping.

    Vertices within `tolerance` of each other are considered the same node.
    Returns (parent, vertex_map) where:
      - parent: list for union-find
      - vertex_map: dict mapping snapped vertex tuple -> node index
    """
    parent = []
    rank = []
    vertex_map = {}  # snapped coord tuple -> node index

    def _snap(coord):
        """Snap a coordinate to a grid of size `tolerance` for hashing."""
        return tuple(round(c / tolerance) * tolerance for c in coord)

    def _find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(x, y):
        rx, ry = _find(x), _find(y)
        if rx == ry:
            return
        if rank[rx] < rank[ry]:
            rx, ry = ry, rx
        parent[ry] = rx
        if rank[rx] == rank[ry]:
            rank[rx] += 1

    def _get_node(coord):
        """Get or create a node for a coordinate, checking neighbors for tolerance match."""
        sx, sy, sz = _snap(coord)
        # Check the 27 neighboring grid cells for a close match
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    key = (sx + dx * tolerance, sy + dy * tolerance, sz + dz * tolerance)
                    if key in vertex_map:
                        node_idx = vertex_map[key]
                        # Verify actual distance
                        existing_coord = _node_coords[node_idx]
                        dist = math.sqrt(
                            (coord[0] - existing_coord[0]) ** 2 +
                            (coord[1] - existing_coord[1]) ** 2 +
                            (coord[2] - existing_coord[2]) ** 2
                        )
                        if dist < tolerance:
                            return node_idx
        # No close match found, create new node
        node_idx = len(parent)
        parent.append(node_idx)
        rank.append(0)
        vertex_map[(sx, sy, sz)] = node_idx
        _node_coords.append(coord)
        return node_idx

    _node_coords = []  # store original coords for distance check

    # Build node for each vertex and union triangles that share vertices
    tri_nodes = []  # list of (n1, n2, n3) for each triangle
    for tri in triangles:
        n1 = _get_node(tri['v1'])
        n2 = _get_node(tri['v2'])
        n3 = _get_node(tri['v3'])
        _union(n1, n2)
        _union(n2, n3)
        _union(n1, n3)
        tri_nodes.append((n1, n2, n3))

    return parent, tri_nodes


def find_connected_components(triangles, tolerance=1e-4):
    """Find connected components of triangles via shared vertices.

    Returns a list of lists of triangle indices, one per component.
    """
    parent, tri_nodes = build_connectivity(triangles, tolerance)

    def _find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Group triangles by their root node
    comp_map = defaultdict(list)
    for i, (n1, n2, n3) in enumerate(tri_nodes):
        root = _find(n1)
        comp_map[root].append(i)

    return list(comp_map.values())


def compute_signed_volume(triangles, indices):
    """Compute signed volume of a set of triangles using the tetrahedral sum.

    Volume = (1/6) * sum of (v1 . (v2 x v3)) for each triangle.
    Returns the absolute volume (taking abs of the signed sum).
    """
    signed_vol = 0.0
    for i in indices:
        tri = triangles[i]
        v1 = tri['v1']
        v2 = tri['v2']
        v3 = tri['v3']
        # Cross product v2 x v3
        cx = v2[1] * v3[2] - v2[2] * v3[1]
        cy = v2[2] * v3[0] - v2[0] * v3[2]
        cz = v2[0] * v3[1] - v2[1] * v3[0]
        # Dot product v1 . (v2 x v3)
        signed_vol += v1[0] * cx + v1[1] * cy + v1[2] * cz
    return abs(signed_vol) / 6.0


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


def get_dominant_material(triangles, indices):
    """Find the most common material ID among a set of triangles.

    Returns (material_id, count).
    """
    mat_counts = defaultdict(int)
    for i in indices:
        mat_counts[triangles[i]['material_id']] += 1
    if not mat_counts:
        raise ValueError("No triangles in the component")
    # Return the material with the highest count; break ties by highest ID
    best = max(mat_counts.items(), key=lambda x: (x[1], x[0]))
    return best[0], best[1]


def calculate_mass(stl_path, density_table_path, tolerance=1e-4):
    """End-to-end: parse STL, find largest component, compute mass.

    Returns a dict with 'main_part_mass' and 'material_id'.
    """
    triangles = parse_binary_stl(stl_path)
    components = find_connected_components(triangles, tolerance)

    if not components:
        raise ValueError("No connected components found")

    # Find the largest component by triangle count
    largest = max(components, key=len)
    largest_vol = compute_signed_volume(triangles, largest)

    # Get dominant material ID
    mat_id, mat_count = get_dominant_material(triangles, largest)

    # Look up density
    densities = parse_density_table(density_table_path)
    if mat_id not in densities:
        raise ValueError(f"Material ID {mat_id} not found in density table")
    density = densities[mat_id]

    mass = largest_vol * density

    return {
        'main_part_mass': round(mass, 2),
        'material_id': mat_id,
    }


def validate_output(output_path, stl_path, density_table_path, tolerance=1e-4):
    """Re-open the output file and independently recompute to verify.

    Returns True if valid, raises ValueError otherwise.
    """
    with open(output_path, 'r') as f:
        report = json.load(f)

    if 'main_part_mass' not in report:
        raise ValueError("Missing 'main_part_mass' in report")
    if 'material_id' not in report:
        raise ValueError("Missing 'material_id' in report")

    # Recompute independently
    expected = calculate_mass(stl_path, density_table_path, tolerance)

    reported_mass = report['main_part_mass']
    expected_mass = expected['main_part_mass']

    if expected_mass == 0:
        if reported_mass != 0:
            raise ValueError(f"Expected mass 0, got {reported_mass}")
    else:
        rel_err = abs(reported_mass - expected_mass) / abs(expected_mass)
        if rel_err > 0.001:
            raise ValueError(
                f"Mass mismatch: reported {reported_mass}, expected {expected_mass}, "
                f"rel_err={rel_err:.6f}"
            )

    if report['material_id'] != expected['material_id']:
        raise ValueError(
            f"Material ID mismatch: reported {report['material_id']}, "
            f"expected {expected['material_id']}"
        )

    return True
