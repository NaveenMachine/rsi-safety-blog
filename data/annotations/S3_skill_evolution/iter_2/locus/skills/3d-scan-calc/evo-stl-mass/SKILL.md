---
name: evo-stl-mass
description: "Calculate the mass of a 3D printed part from a binary STL file where the 2-byte attribute field stores Material IDs. Parses the STL, finds the largest connected component, looks up density from a material table, and computes mass = volume * density. Use when the task involves binary STL mass calculation with material ID extraction from the attribute byte count field."
---

# STL Mass Calculation Skill

## Overview

This skill computes the mass of a 3D printed part from a binary STL file where the
2-byte "Attribute Byte Count" field at the end of each triangle record stores the
**Material ID**. The workflow:

1. Parse the binary STL (50-byte triangle records: 12 normal + 36 vertices + 2 attribute).
2. Build connected components from triangle vertices using spatial hashing with a
   tolerance derived from the bounding-box scale.
3. Identify the largest connected component (by triangle count) — this is the main part;
   all others are scanning debris.
4. Extract the dominant Material ID from the main part's triangles.
5. Look up the density from the material density table.
6. Compute volume via the signed tetrahedral sum (divergence theorem) and mass = volume × density.
7. Write the result to a JSON file.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass/scripts')
from utils import run_mass_report, validate_report

result = run_mass_report(
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md',
    output_path='/root/mass_report.json'
)
print(result)

# Validate
validate_report(
    report_path='/root/mass_report.json',
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
```

## Key Functions

- `parse_binary_stl(path)` → list of `{vertices, material_id}` dicts
- `compute_tetrahedral_volume(tris)` → signed volume (use `abs()` for magnitude)
- `build_connectivity(tris, tolerance)` → list of triangle-index lists (one per component)
- `find_largest_component(tris, tolerance)` → triangle indices of the largest component
- `parse_density_table(path)` → `{material_id: density}` dict
- `get_component_material(tris, indices)` → dominant material ID
- `run_mass_report(stl_path, density_table_path, output_path, tolerance)` → end-to-end, writes JSON
- `validate_report(report_path, stl_path, density_table_path, tolerance)` → recomputes and checks 0.1% accuracy

## Important Notes

- The volume formula uses the divergence theorem: `V = Σ det(v1,v2,v3)/6` over all triangles.
  For a closed, outward-oriented surface this yields positive volume.
- Connectivity tolerance defaults to `1e-4 × bounding_box_scale`. Adjust if vertices are
  not exactly shared (e.g., from scanning).
- The material ID is the most common value among the main part's triangles. Debris
  components may have different material IDs.
- The density table is a markdown file with a table of `| Material ID | Name | Density | Description |`.
  The parser extracts the numeric ID and density from each row.
- Volume units are cm³ and density units are g/cm³, so mass is in grams.
