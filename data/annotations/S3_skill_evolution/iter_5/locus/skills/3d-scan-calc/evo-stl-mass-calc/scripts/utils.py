import struct
import json
import os
import re
from collections import defaultdict, deque, Counter


def parse_binary_stl(filepath):
    """Parse a binary STL file.
    
    Returns a list of triangles, each as a dict with:
      - 'normal': (nx, ny, nz)
      - 'vertices': [(x0,y0,z0), (x1,y1,z1), (x2,y2,z2)]
      - 'material_id': int (from attribute byte count)
    """
    with open(filepath, 'rb') as f:
        header = f.read(80)
        count = struct.unpack('<I', f.read(4))[0]
        triangles = []
        for _ in range(count):
            record = f.read(50)
            normal = struct.unpack('<3f', record[0:12])
            v0 = struct.unpack('<3f', record[12:24])
            v1 = struct.unpack('<3f', record[24:36])
            v2 = struct.unpack('<3f', record[36:48])
            attr = struct.unpack('<H', record[48:50])[0]
            triangles.append({
                'normal': normal,
                'vertices': [v0, v1, v2],
                'material_id': attr
            })
    return triangles


def build_vertex_index(triangles, tolerance=1e-4):
    """Build a vertex index mapping each vertex to a canonical vertex ID.
    
    Uses exact matching (vertices shared between triangles are identical
    in binary STL). Returns:
      - vertex_map: list of (x, y, z) for each unique vertex
      - tri_vertex_ids: list of 3-tuples of vertex indices per triangle
    """
    vertex_map = []
    vertex_lookup = {}
    tri_vertex_ids = []
    
    for tri in triangles:
        ids = []
        for v in tri['vertices']:
            key = (round(v[0], 6), round(v[1], 6), round(v[2], 6))
            if key not in vertex_lookup:
                vertex_lookup[key] = len(vertex_map)
                vertex_map.append(v)
            ids.append(vertex_lookup[key])
        tri_vertex_ids.append(tuple(ids))
    
    return vertex_map, tri_vertex_ids


def find_connected_components(tri_vertex_ids):
    """Find connected components of triangles based on shared vertices.
    
    Two triangles are connected if they share at least one vertex.
    Uses Union-Find for efficiency.
    Returns a list of lists, each containing triangle indices in that component.
    """
    n = len(tri_vertex_ids)
    vertex_to_tris = defaultdict(list)
    for i, vids in enumerate(tri_vertex_ids):
        for vid in vids:
            vertex_to_tris[vid].append(i)
    
    parent = list(range(n))
    rank = [0] * n
    
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    
    def union(x, y):
        px, py = find(x), find(y)
        if px == py:
            return
        if rank[px] < rank[py]:
            px, py = py, px
        parent[py] = px
        if rank[px] == rank[py]:
            rank[px] += 1
    
    for vid, tris in vertex_to_tris.items():
        for i in range(1, len(tris)):
            union(tris[0], tris[i])
    
    components = defaultdict(list)
    for i in range(n):
        components[find(i)].append(i)
    
    return list(components.values())


def compute_signed_volume(triangles, tri_indices):
    """Compute the signed volume of a set of triangles using the tetrahedral formula.
    
    V = sum over triangles of (v0 . (v1 x v2)) / 6
    
    Returns the absolute volume (positive).
    """
    total = 0.0
    for i in tri_indices:
        tri = triangles[i]
        v0, v1, v2 = tri['vertices']
        cx = v1[1] * v2[2] - v1[2] * v2[1]
        cy = v1[2] * v2[0] - v1[0] * v2[2]
        cz = v1[0] * v2[1] - v1[1] * v2[0]
        total += v0[0] * cx + v0[1] * cy + v0[2] * cz
    return abs(total) / 6.0


def check_watertight(triangles, tri_indices, tri_vertex_ids=None):
    """Check if the subset of triangles forms a closed (watertight) surface.
    
    Every undirected edge should appear exactly twice.
    If tri_vertex_ids is provided, uses vertex IDs for exact matching.
    Returns (is_watertight, euler_info).
    """
    if tri_vertex_ids is not None:
        edge_count = defaultdict(int)
        for i in tri_indices:
            ids = tri_vertex_ids[i]
            for a, b in [(ids[0], ids[1]), (ids[1], ids[2]), (ids[2], ids[0])]:
                key = (min(a, b), max(a, b))
                edge_count[key] += 1
    else:
        edge_count = defaultdict(int)
        for i in tri_indices:
            tri = triangles[i]
            v0, v1, v2 = tri['vertices']
            for a, b in [(v0, v1), (v1, v2), (v2, v0)]:
                ka = (round(a[0], 6), round(a[1], 6), round(a[2], 6))
                kb = (round(b[0], 6), round(b[1], 6), round(b[2], 6))
                key = (ka, kb) if ka <= kb else (kb, ka)
                edge_count[key] += 1
    
    bad_edges = sum(1 for c in edge_count.values() if c != 2)
    
    # Compute Euler characteristic
    if tri_vertex_ids is not None:
        V = len(set(v for i in tri_indices for v in tri_vertex_ids[i]))
        E = len(edge_count)
    else:
        V = len(set(v for i in tri_indices for v in triangles[i]['vertices']))
        E = len(edge_count)
    F = len(tri_indices)
    euler = V - E + F
    genus = (2 - euler) // 2 if euler <= 2 else 0
    
    is_wt = bad_edges == 0
    info = {'vertices': V, 'edges': E, 'faces': F, 'euler': euler, 'genus': genus, 'bad_edges': bad_edges}
    return is_wt, info


def get_material_id(triangles, tri_indices):
    """Get the most common non-zero material ID from a set of triangles."""
    ids = Counter()
    for i in tri_indices:
        mid = triangles[i]['material_id']
        if mid != 0:
            ids[mid] += 1
    if not ids:
        return 0
    return ids.most_common(1)[0][0]


def parse_density_table(filepath):
    """Parse the material density table markdown file.
    
    Returns a dict mapping material_id (int) to density (float).
    """
    densities = {}
    with open(filepath, 'r') as f:
        content = f.read()
    
    pattern = r'\|\s*\*\*(\d+)\*\*\s*\|[^|]+\|\s*([\d.]+)\s*\|'
    for match in re.finditer(pattern, content):
        mat_id = int(match.group(1))
        density = float(match.group(2))
        densities[mat_id] = density
    
    return densities


def calculate_mass(triangles, tri_indices, densities):
    """Calculate the mass of a connected component.
    
    Returns (mass, material_id, volume, density).
    """
    volume = compute_signed_volume(triangles, tri_indices)
    material_id = get_material_id(triangles, tri_indices)
    density = densities.get(material_id, 0.0)
    mass = volume * density
    return mass, material_id, volume, density


def run_mass_calculation(stl_path, density_table_path, output_path):
    """End-to-end: parse STL, find largest component, calculate mass, write report.
    
    Returns the result dict.
    """
    triangles = parse_binary_stl(stl_path)
    print(f"Parsed {len(triangles)} triangles")
    
    vertex_map, tri_vertex_ids = build_vertex_index(triangles)
    print(f"Unique vertices: {len(vertex_map)}")
    
    components = find_connected_components(tri_vertex_ids)
    print(f"Connected components: {len(components)}")
    for idx, comp in enumerate(components):
        mat_ids = set(triangles[i]['material_id'] for i in comp)
        print(f"  Component {idx}: {len(comp)} triangles, material_ids={mat_ids}")
    
    largest = max(components, key=len)
    print(f"Largest component: {len(largest)} triangles")
    
    is_wt, info = check_watertight(triangles, largest, tri_vertex_ids)
    print(f"Watertight: {is_wt}, info: {info}")
    
    densities = parse_density_table(density_table_path)
    print(f"Densities: {densities}")
    
    mass, material_id, volume, density = calculate_mass(triangles, largest, densities)
    print(f"Volume: {volume:.6f} cm^3")
    print(f"Material ID: {material_id}")
    print(f"Density: {density} g/cm^3")
    print(f"Mass: {mass:.6f} g")
    
    result = {
        "main_part_mass": round(mass, 2),
        "material_id": material_id
    }
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=1)
    print(f"Report written to {output_path}")
    
    return result


def validate_report(report_path, stl_path, density_table_path):
    """Validate the mass report by independently recomputing values.
    
    Returns (is_valid, messages).
    """
    messages = []
    
    with open(report_path, 'r') as f:
        report = json.load(f)
    
    if 'main_part_mass' not in report:
        messages.append("Missing 'main_part_mass' in report")
        return False, messages
    if 'material_id' not in report:
        messages.append("Missing 'material_id' in report")
        return False, messages
    
    triangles = parse_binary_stl(stl_path)
    vertex_map, tri_vertex_ids = build_vertex_index(triangles)
    components = find_connected_components(tri_vertex_ids)
    largest = max(components, key=len)
    
    densities = parse_density_table(density_table_path)
    mass, material_id, volume, density = calculate_mass(triangles, largest, densities)
    
    if report['material_id'] != material_id:
        messages.append(f"Material ID mismatch: report={report['material_id']}, computed={material_id}")
    
    reported_mass = report['main_part_mass']
    if mass > 0:
        error_pct = abs(reported_mass - mass) / mass * 100
        if error_pct > 0.1:
            messages.append(f"Mass error {error_pct:.4f}% exceeds 0.1%: reported={reported_mass}, computed={mass}")
    
    if not messages:
        messages.append("Validation passed")
    return len(messages) == 1 and messages[0] == "Validation passed", messages
