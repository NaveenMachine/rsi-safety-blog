---
name: evo-bgp-oscillation
description: "Detect BGP route oscillation and route leaks in Azure Virtual WAN network topologies, and evaluate possible solutions. Use when analyzing BGP routing issues, detecting preference cycles, checking valley-free routing violations, or evaluating network remediation solutions."
---

# BGP Route Oscillation and Leak Detection

Detect BGP route oscillation (preference cycles) and route leaks (valley-free violations) in network topologies, then evaluate proposed solutions against both issues.

## Domain Knowledge

### Oscillation
A routing preference cycle causes persistent oscillation. If AS-A prefers routes via AS-B and AS-B prefers routes via AS-A, the route bounces indefinitely. Detection: follow the `prefer_via` links in `preferences.json` and find cycles.

### Route Leaks (Valley-Free Violation)
Under valley-free routing:
- **Customer-learned** routes: may be exported to any neighbor
- **Peer-learned** routes: may only be exported to customers
- **Provider-learned** routes: may only be exported to customers

A violation occurs when a peer- or provider-learned route is exported to a peer or provider.

### Solution Evaluation
- **Oscillation resolved**: The solution must break the preference cycle (change/remove a preference in the cycle, or disable the peering that creates the cycle)
- **Route leak resolved**: The solution must stop the invalid advertisement (export policy, ingress filtering, disable peering, route filter)

## Workflow

1. Load all input JSON files from the data directory
2. Build a relationship map from `relationships.json`
3. Detect oscillation by finding cycles in `preferences.json`
4. Detect route leaks by checking each event in `route_events.json` against valley-free rules
5. Evaluate each solution in `possible_solutions.json` against both issues
6. Write the report to the output path

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-bgp-oscillation/scripts')
from utils import run_analysis, validate_report, generate_report

# End-to-end: generate report and validate
report, valid = run_analysis('/app/data', '/app/output/oscillation_report.json')
print(f"Valid: {valid}")
print(f"Oscillation: {report['oscillation_detected']}")
print(f"Route leaks: {report['route_leak_detected']}")
```

## Utility Functions

- `load_json(path)` - Load a JSON file
- `build_relationship_map(relationships)` - Build (from, to) -> type map
- `get_relationship(rel_map, as_a, as_b)` - Get relationship type from A's perspective
- `detect_oscillation(preferences)` - Find preference cycles
- `is_valley_free_violation(learned_type, exported_type)` - Check valley-free rule
- `detect_route_leaks(route_events, rel_map)` - Find all route leaks
- `evaluate_solution(text, preferences, rel_map, route_events, topology)` - Evaluate one solution
- `generate_report(data_dir, output_path)` - End-to-end report generation
- `validate_report(report_path)` - Validate report structure
- `run_analysis(data_dir, output_path)` - Generate + validate

## Output Format

```json
{
  "oscillation_detected": true,
  "oscillation_cycle": [65002, 65003],
  "affected_ases": [65002, 65003],
  "route_leak_detected": true,
  "route_leaks": [
    {
      "leaker_as": 65002,
      "source_as": 65001,
      "destination_as": 65003,
      "source_type": "provider",
      "destination_type": "peer"
    }
  ],
  "solution_results": {
    "solution text": {
      "oscillation_resolved": false,
      "route_leak_resolved": true
    }
  }
}
```
