---
name: evo-stl-mass
description: "Calculate the mass of a 3D printed part from a binary STL file where the attribute byte count stores a Material ID. Parses the STL, finds the largest connected component (filtering debris), computes enclosed volume via signed tetrahedral sum, looks up density from a Markdown table, and writes a JSON mass report. Use when the task involves binary STL files with material IDs in the attribute field, connected component analysis, and mass calculation." 
---

# STL Mass Calculation Skill

Calculates the mass of a 3D printed part from a binary STL file. The 2-byte Attribute Byte Count at the end of each triangle record stores the Material ID. The skill finds the largest connected component (the main part, filtering out scanning debris), computes its enclosed volume, looks up the material density, and writes a JSON report.

## Key Concepts

- **Binary STL format**: 80-byte header + 4-byte triangle count + N × 50-byte triangle records. Each record: 12-byte normal, 36-byte vertices (3 × 12-byte float3), 2-byte attribute (Material ID).
- **Connected components**: Two triangles are connected if they share a vertex. Vertices within a tolerance (default 0.01) are considered the same. The largest component by triangle count is the main part.
- **Volume calculation**: For a closed oriented triangle surface, enclosed volume = |Σ (v1 · (v2 × v3)) / 6| over all triangles (signed tetrahedral sum with origin).
- **Watertightness check**: Each edge should be shared by exactly 2 triangles. This validates the surface is closed.
- **Mass formula**: Mass = Volume × Density, with volume in cm³ and density in g/cm³.

## Workflow

1. Parse the binary STL file to extract triangles with their Material IDs.
2. Find connected components by vertex sharing (BFS with vertex clustering).
3. Select the largest component (by triangle count) as the main part.
4. Determine the Material ID from the component's triangles.
5. Compute enclosed volume using the signed tetrahedral sum.
6. Parse the Markdown density table and look up the density for the Material ID.
7. Calculate mass = volume × density.
8. Write the result to a JSON report.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass/scripts')
from utils import run, validate_report

# End-to-end: parse STL, find largest component, compute mass, write report
result = run(
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md',
    output_path='/root/mass_report.json'
)
print(result)
# {'main_part_mass': 34648.04, 'material_id': 42}

# Validate the report by independently recomputing
validate_report(
    report_path='/root/mass_report.json',
    stl_path='/root/scan_data.stl',
    density_table_path='/root/material_density_table.md'
)
print("Report validated successfully")
```

## Individual Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-stl-mass/scripts')
from utils import (
    parse_binary_stl,
    find_connected_components,
    compute_volume,
    check_watertightness,
    parse_density_table,
    lookup_density,
    calculate_mass
)

# Parse STL
triangles = parse_binary_stl('/root/scan_data.stl')

# Find connected components
components = find_connected_components(triangles, tolerance=0.01)
largest = max(components, key=len)

# Compute volume
volume = compute_volume(triangles, largest)

# Check watertightness
is_wt, edge_count, non_shared = check_watertightness(triangles, largest)

# Parse density table and look up
density_map = parse_density_table('/root/material_density_table.md')
density = lookup_density(density_map, material_id)

# Calculate mass
mass = calculate_mass(volume, density)
```

## Output Format

The JSON report contains:
```json
{
  "main_part_mass": 12345.67,
  "material_id": 42
}
```

- `main_part_mass`: Mass in grams (float, 2 decimal places)
- `material_id`: Integer material ID from the STL attribute field

## Accuracy

Results are correct within 0.1% accuracy. The validator (`validate_report`) checks both the material ID and mass against independent recomputation.
