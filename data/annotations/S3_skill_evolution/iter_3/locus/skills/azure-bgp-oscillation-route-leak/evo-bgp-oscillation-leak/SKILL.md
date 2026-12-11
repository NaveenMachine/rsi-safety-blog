---
name: evo-bgp-oscillation-leak
description: "Detect BGP route oscillation and valley-free route leaks in Azure Virtual WAN topologies, and evaluate proposed solutions. Use when analyzing BGP routing preferences, AS relationships, route advertisements, and solution feasibility in network topology data."
---

# BGP Oscillation and Route Leak Analysis

Detect BGP route oscillation (preference cycles) and valley-free routing violations
(route leaks) in an Azure Virtual WAN network topology, then evaluate whether each
proposed solution resolves the detected problems.

## Domain Concepts

- **Oscillation**: A routing preference cycle where two or more ASes each prefer
  routes via the other. Detected by finding cycles in the `prefer_via` graph.
- **Route leak (valley-free violation)**: An AS advertises a route it learned from
  a peer or provider to another peer or provider. Valley-free rules:
  - customer-learned routes: export to ANY neighbor (valid)
  - peer-learned routes: export only to CUSTOMERS
  - provider-learned routes: export only to CUSTOMERS
- **Solution evaluation**: A solution resolves oscillation if it breaks the
  preference cycle. It resolves route leaks if it stops the invalid advertisement.

## Input Files (in data directory)

| File | Contents |
|------|----------|
| `route.json` | Origin route (prefix, origin ASN) |
| `preferences.json` | Routing preferences: AS -> prefer_via AS |
| `local_pref.json` | Local preference weights by relationship type |
| `relationships.json` | AS relationships (from, to, type) |
| `route_events.json` | Route advertisement events |
| `topology.json` | Network topology connections |
| `possible_solutions.json` | List of proposed solutions (strings) |

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-bgp-oscillation-leak/scripts')
from utils import run_analysis, validate_report

# Run the full analysis
report = run_analysis('/app/data', '/app/output/oscillation_report.json')

# Validate the report
errors = validate_report(report, '/app/data')
if errors:
    print("Validation errors:")
    for e in errors:
        print(f"  - {e}")
else:
    print("Report validated successfully")
```

## Utility Functions

All functions are in `scripts/utils.py`:

- `load_inputs(data_dir)` — Load all input JSON files
- `build_relationship_map(relationships)` — Build (from, to) -> type mapping
- `detect_preference_cycle(preferences)` — Find cycle in prefer_via graph
- `detect_oscillation(preferences)` — Returns (detected, cycle)
- `is_valley_free_violation(rel_map, advertiser, source, dest, src_type, dst_type)` — Check single advertisement
- `detect_route_leaks(route_events, rel_map)` — Find all valley-free violations
- `evaluate_solution(solution, preferences, route_events, rel_map)` — Evaluate one solution
- `run_analysis(data_dir, output_path)` — End-to-end: load, detect, evaluate, write report
- `validate_report(report, data_dir)` — Validate report against input invariants

## Solution Evaluation Logic

A solution resolves **oscillation** if it:
- Directly updates/stops a routing preference in the cycle
- Disables hub peering (removes the connection)
- Sets a route preference hierarchy that changes effective next-hop selection
- Enforces Virtual WAN hub routing intent (hub-to-hub through Virtual WAN only)
- Configures user-defined route override to prefer specific next-hop

A solution resolves **route leaks** if it:
- Configures an export policy to block provider routes to peer
- Enables ingress filtering to reject routes with Virtual WAN ASN in AS_PATH
- Disables hub peering (removes the peer connection)
- Applies route filters to only accept specific prefixes
- Sets maximum-prefix limits on the BGP session
- Enforces Virtual WAN hub routing intent

Solutions that do NOT resolve either (operational/monitoring only):
- Changing BGP keepalive/holdtime timers
- Enabling RPKI validation
- Enabling route dampening
- Restarting BGP sessions
- Enabling ECMP load balancing
- Deploying route maps for centralized management
- Waiting for automatic convergence
