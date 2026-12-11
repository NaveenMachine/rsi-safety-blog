---
name: evo-stl-mass-calculator
description: "Parse binary STL files with material IDs in attribute bytes, find the largest connected component, compute its volume via signed tetrahedral sum, look up density from a markdown table, and calculate mass. Use when tasks involve 3D printed part mass calculation from STL scans with material metadata."
---

# STL Mass Calculator

Calculates the mass of the main part in a binary STL scan by:
1. Parsing the STL (material ID stored in the 2-byte attribute field)
2. Finding the largest connected component (filtering debris)
3. Computing enclosed volume via signed tetrahedral divergence
4. Looking up density from a markdown material table
5. Writing a JSON mass report

## Key Concepts

- **Binary STL format**: 80-byte header + 4-byte triangle count + N x 50-byte records
  - Each record: 12B normal + 36B vertices + 2B attribute (material ID)
- **Connected components**: Triangles sharing a vertex belong to the same component.
  Use Union-Find with rounded vertex keys (4 decimal places) for tolerance.
- **Volume**: Signed tetrahedral sum: V = |sum(det(v1,v2,v3)/6)| for all triangles.
  This works for closed oriented surfaces. The absolute value handles winding.
- **Unit conversion**: STL coordinates are in mm. Volume in mm^3. Convert to cm^3 by dividing by 1000.
- **Mass**: mass(g) = volume(cm^3) x density(g/cm^3)

## End-to-End Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass-calculator/scripts')
from utils import run_end_to_end, validate_report

# Run the full pipeline
report = run_end_to_end(
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md',
    output_path='/root/mass_report.json'
)
print(report)

# Validate the output
validate_report(
    report_path='/root/mass_report.json',
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
print("Validation passed")
```

## Utility Functions

All functions are in `scripts/utils.py`:

- `parse_binary_stl(filepath)` - list of (normal, v1, v2, v3, material_id)
- `build_vertex_index(triangles)` - (vert_map, tri_vert_indices)
- `find_connected_components(triangles, tol=1e-4)` - list of triangle index lists
- `compute_signed_volume(triangles, tri_indices)` - absolute volume in mm^3
- `get_dominant_material(triangles, tri_indices)` - most common material ID
- `parse_density_table(filepath)` - dict mapping material_id to density
- `mm3_to_cm3(volume_mm3)` - volume in cm^3
- `calculate_mass(volume_mm3, density)` - mass in grams
- `find_largest_component(triangles)` - (tri_indices, volume_mm3, material_id)
- `run_end_to_end(stl_path, density_table_path, output_path)` - report dict
- `validate_report(report_path, stl_path, density_table_path)` - True

## Output Format

```json
{
 "main_part_mass": 34.65,
 "material_id": 42
}
```

- `main_part_mass`: mass in grams, rounded to 2 decimal places
- `material_id`: integer material ID from the attribute bytes

## Important Notes

- The 2-byte Attribute Byte Count at the end of each triangle record stores the Material ID
- Debris components (small disconnected fragments) are filtered by selecting the largest component by volume
- The density table is a markdown file with a table of Material ID to Density (g/cm^3)
- Volume must be in cm^3 when multiplied by density in g/cm^3 to get mass in grams
