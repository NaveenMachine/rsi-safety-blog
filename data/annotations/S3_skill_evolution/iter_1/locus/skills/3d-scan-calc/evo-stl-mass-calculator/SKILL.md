---
name: evo-stl-mass-calculator
description: "Parse binary STL files where the attribute byte count stores Material IDs, find the largest connected component by vertex connectivity, compute volume via signed tetrahedral sum, look up density from a markdown table, and produce a mass report JSON. Use when the task involves calculating mass from a binary STL with proprietary material attributes."
---

# STL Mass Calculator

Calculates the mass of the largest connected component in a binary STL file where the 2-byte attribute field stores the Material ID.

## Workflow

1. **Parse** the binary STL (80-byte header, 4-byte triangle count, 50-byte records).
2. **Build connectivity** using union-find with tolerance-based vertex snapping.
3. **Identify** the largest connected component by triangle count.
4. **Compute volume** via the signed tetrahedral sum: `V = (1/6) * Σ v1·(v2×v3)`.
5. **Look up density** from the material density table (markdown).
6. **Calculate mass** = Volume × Density.
7. **Write** the result to a JSON report.

## Usage (end-to-end)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass-calculator/scripts')
from utils import calculate_mass, validate_output

# Compute the mass report
result = calculate_mass(
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
print(result)
# Write the report
import json
with open('/root/mass_report.json', 'w') as f:
    json.dump(result, f, indent=2)

# Validate the output
ok = validate_output(
    output_path='/root/mass_report.json',
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
print(f'Validation: {"PASSED" if ok else "FAILED"}')
```

## Key Functions

| Function | Purpose |
|---|---|
| `parse_binary_stl(filepath)` | Parse binary STL → list of triangle dicts with material_id |
| `build_connectivity(triangles, tolerance)` | Union-find with vertex snapping |
| `find_connected_components(triangles, tolerance)` | Group triangles into connected components |
| `compute_signed_volume(triangles, indices)` | Tetrahedral sum volume for a triangle set |
| `parse_density_table(filepath)` | Parse markdown density table → {mat_id: density} |
| `get_dominant_material(triangles, indices)` | Most common material ID in a component |
| `calculate_mass(stl_path, density_table_path, tolerance)` | End-to-end orchestration |
| `validate_output(output_path, stl_path, density_table_path)` | Re-open and recompute to verify |

## Important Details

- **Tolerance**: Default 1e-4 is appropriate for float32 STL coordinates. Adjust if coordinate scale differs.
- **Volume sign**: The tetrahedral sum gives signed volume; take `abs()` for the final result.
- **Material ID**: Read from the 2-byte unsigned short at offset 48 in each 50-byte triangle record.
- **Largest component**: Determined by triangle count, not volume or bounding box.
- **Units**: STL coordinates are in mm by default; the density table uses g/cm³. The task instruction defines the expected units — verify consistency.
