---
name: evo-stl-mass-calc
description: "Calculate the mass of a 3D printed part from a binary STL file. Parses binary STL triangles, identifies the largest connected component (filtering scanning debris), extracts Material ID from the attribute byte count field, looks up density from a markdown density table, computes enclosed volume via signed tetrahedral sum, and writes a JSON mass report. Use when the task involves binary STL parsing, connected component analysis, mesh volume calculation, or mass computation from scan data with embedded material IDs."
---

# STL Mass Calculator

Calculates the mass of the main 3D-printed part from a binary STL file that stores
Material IDs in the 2-byte attribute field at the end of each triangle record.

## Workflow

1. **Parse** the binary STL: read 80-byte header, 4-byte triangle count, then 50-byte
   records (normal + 3 vertices + attribute). The attribute byte count stores the Material ID.
2. **Build vertex index**: map each vertex to a canonical ID using exact coordinate matching
   (binary STL reuses identical vertex values for shared corners).
3. **Find connected components**: use Union-Find over triangles sharing vertices.
   The largest component (by triangle count) is the main part; smaller components are debris.
4. **Compute volume**: signed tetrahedral sum `V = |sum(v0 . (v1 x v2)) / 6|` over all
   triangles in the main component. For a closed oriented surface this gives the enclosed volume.
5. **Verify watertightness**: check that every undirected edge appears exactly twice and
   Euler characteristic V-E+F = 2 (genus 0).
6. **Extract Material ID**: the most common non-zero material ID in the main component.
7. **Look up density**: parse the markdown density table for the matching Material ID.
8. **Calculate mass**: `mass = volume * density`. Write JSON report.

## Key Domain Knowledge

- Binary STL format: 80-byte header + 4-byte uint32 triangle count + N × 50-byte records.
  Each record: 12B normal (3×float32) + 36B vertices (9×float32) + 2B attribute (uint16).
- The attribute byte count is repurposed by some applications to store Material IDs.
- Connected components are determined by shared vertices, not by file order or material ID.
- The signed tetrahedral formula works for any closed oriented triangle surface regardless
  of winding (take absolute value).
- Euler characteristic for a closed genus-0 surface: V - E + F = 2.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass-calc/scripts')
from utils import run_mass_calculation, validate_report

# End-to-end: parse, find largest component, compute mass, write report
result = run_mass_calculation(
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md',
    output_path='/root/mass_report.json'
)
print(result)  # {'main_part_mass': <float>, 'material_id': <int>}

# Validate the report
valid, messages = validate_report(
    report_path='/root/mass_report.json',
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
print(f"Valid: {valid}")
for msg in messages:
    print(f"  {msg}")
```

## Available Functions

All in `scripts/utils.py`:

| Function | Purpose |
|---|---|
| `parse_binary_stl(filepath)` | Parse binary STL → list of triangle dicts |
| `build_vertex_index(triangles)` | Map vertices to canonical IDs |
| `find_connected_components(tri_vertex_ids)` | Union-Find over shared vertices |
| `compute_signed_volume(triangles, tri_indices)` | Tetrahedral volume formula |
| `check_watertight(triangles, tri_indices, tri_vertex_ids)` | Edge + Euler check |
| `get_material_id(triangles, tri_indices)` | Most common non-zero material ID |
| `parse_density_table(filepath)` | Parse markdown density table → {id: density} |
| `calculate_mass(triangles, tri_indices, densities)` | Volume × density |
| `run_mass_calculation(stl, table, output)` | End-to-end pipeline |
| `validate_report(report, stl, table)` | Independent recomputation check |

## Output Format

```json
{
  "main_part_mass": 12345.67,
  "material_id": 42
}
```

## Important Notes

- Use undirected edges (min,max vertex pair) for watertightness checking.
- The largest component by triangle count is the main part — do not assume file order.
- Material ID 0 typically means no material / noise; filter it when extracting the ID.
- Volume units depend on the STL coordinate units (assumed cm here per the density table).
- Accuracy requirement: 0.1% — the signed tetrahedral sum on a closed mesh is exact.
