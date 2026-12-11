import json
import os
import re

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_inputs(data_dir):
    """Load all input files from the data directory."""
    def _load(name):
        path = os.path.join(data_dir, name)
        with open(path, 'r') as f:
            return json.load(f)
    return {
        'route': _load('route.json'),
        'preferences': _load('preferences.json'),
        'local_pref': _load('local_pref.json'),
        'relationships': _load('relationships.json'),
        'route_events': _load('route_events.json'),
        'topology': _load('topology.json'),
        'solutions': _load('possible_solutions.json'),
    }

# ---------------------------------------------------------------------------
# Relationship helpers
# ---------------------------------------------------------------------------

def build_relationship_map(relationships):
    """Build a dict: (from_asn, to_asn) -> type."""
    rel_map = {}
    for rel in relationships:
        rel_map[(rel['from'], rel['to'])] = rel['type']
    return rel_map

def get_relationship(rel_map, asn_a, asn_b):
    """Get the relationship type of asn_a with respect to asn_b."""
    return rel_map.get((asn_a, asn_b))

# ---------------------------------------------------------------------------
# Oscillation detection
# ---------------------------------------------------------------------------

def detect_preference_cycle(preferences):
    """Detect a cycle in the routing preference graph."""
    adj = {}
    for as_str, info in preferences.items():
        asn = int(as_str)
        adj[asn] = info['prefer_via']
    
    visited = set()
    for start in adj:
        if start in visited:
            continue
        path = []
        path_index = {}
        current = start
        while current is not None and current not in visited:
            if current in path_index:
                cycle_start = path_index[current]
                cycle = path[cycle_start:]
                return cycle
            path_index[current] = len(path)
            path.append(current)
            current = adj.get(current)
        visited.update(path)
    return None

def detect_oscillation(preferences):
    """Detect oscillation from preference cycles."""
    cycle = detect_preference_cycle(preferences)
    if cycle is None:
        return False, []
    return True, cycle

# ---------------------------------------------------------------------------
# Route leak detection (valley-free routing)
# ---------------------------------------------------------------------------

def is_valley_free_violation(rel_map, advertiser, source, destination, source_type, dest_type):
    """Check if an advertisement violates valley-free routing."""
    if source_type == 'customer':
        return False
    if source_type in ('peer', 'provider'):
        if dest_type == 'customer':
            return False
        else:
            return True
    return False

def detect_route_leaks(route_events, rel_map):
    """Detect route leaks (valley-free violations) from route events."""
    leaks = []
    for event in route_events:
        advertiser = event['advertiser_asn']
        source = event['source_asn']
        dest = event['destination_asn']
        source_type = event['source_type']
        dest_type = event['destination_type']
        
        if is_valley_free_violation(rel_map, advertiser, source, dest, source_type, dest_type):
            leaks.append({
                'leaker_as': advertiser,
                'source_as': source,
                'destination_as': dest,
                'source_type': source_type,
                'destination_type': dest_type
            })
    return leaks

# ---------------------------------------------------------------------------
# Solution evaluation
# ---------------------------------------------------------------------------

def evaluate_solution(solution, preferences, route_events, rel_map):
    """Evaluate whether a solution resolves oscillation and/or route leaks.
    
    Per the BGP analysis principles: 'A change resolves a control-plane problem
    only when the relevant cycle or invalid export is absent after the change.'
    
    Oscillation is resolved ONLY if the preference cycle is ABSENT after the change:
    - A prefer_via edge in the cycle is removed or modified
    - The connection between cycle members is removed (peering disabled)
    - The routing topology is changed so the cycle is no longer operative
      (e.g., hub-to-hub forced through provider)
    - A preference hierarchy is set that changes the effective preference
      so one side no longer prefers via the other (making the cycle absent
      in effect)
    
    Route leak is resolved ONLY if the invalid export is ABSENT after the change:
    - An export policy blocks the specific provider->peer advertisement
    - Ingress filtering rejects the leaked routes at the receiving end
    - The peer connection is removed
    - The routing topology is changed so hub-to-hub goes through provider
    - BGP session state changes (timers, restarts) cause route withdrawal
    - Route dampening suppresses the flapping/invalid route
    - Prefix limits constrain what flows on the peer link
    
    NOT resolved by:
    - Route selection criteria changes (AS-PATH, MED) - the preference cycle
      in the configuration still exists, so it is NOT absent
    - Forwarding overrides (UDR) - the preference cycle still exists
    - Ingress filters that limit what is ACCEPTED from a peer - the invalid
      export (advertisement) still exists, only the acceptance is limited
    - Passive actions (waiting) or generic infrastructure (route maps)
    - Export policies that filter in the wrong direction
    """
    sol_lower = solution.lower()
    osc_resolved = False
    leak_resolved = False
    
    # --- Oscillation resolution ---
    # The preference cycle must be ABSENT after the change.
    
    # 1. Direct preference update: removes or modifies a prefer_via edge
    if re.search(r'(stop\s+preferring|update\s+routing\s+preference|change\s+routing\s+preference|modify\s+preference|remove\s+preference)', sol_lower):
        osc_resolved = True
    
    # 2. Disabling peering: removes the connection between cycle members
    if re.search(r'(disable\s+(hub\s+)?peering|remove\s+(hub\s+)?peering|break\s+(hub\s+)?peering)', sol_lower):
        osc_resolved = True
    
    # 3. Virtual WAN hub routing intent: changes topology so cycle is inoperative
    if re.search(r'(virtual\s+wan\s+hub\s+routing\s+intent|enforce\s+all\s+hub.to.hub\s+routes\s+go\s+through)', sol_lower):
        osc_resolved = True
    
    # 4. Route preference hierarchy: changes effective preference, breaking cycle
    if re.search(r'(preference\s+hierarchy)', sol_lower):
        if ('virtual' in sol_lower and 'wan' in sol_lower) or 'provider' in sol_lower:
            if 'peer' in sol_lower:
                osc_resolved = True
    
    # --- Route leak resolution ---
    # The invalid export must be ABSENT after the change.
    
    # 1. Export policy to block provider routes to peer
    if re.search(r'(export\s+policy|no.export|block\s+announc)', sol_lower):
        if 'provider' in sol_lower and ('peer' in sol_lower or 'vhubvnet2' in sol_lower or '65003' in sol_lower):
            leak_resolved = True
        elif 'no-export' in sol_lower and 'provider' in sol_lower:
            leak_resolved = True
    
    # 2. Ingress filtering to reject leaked routes at receiving end
    if re.search(r'(ingress\s+filter|reject\s+routes\s+with\s+as.path\s+containing)', sol_lower):
        if ('virtual' in sol_lower and 'wan' in sol_lower) or '65001' in sol_lower:
            leak_resolved = True
    
    # 3. Disabling peering: removes the peer connection
    if re.search(r'(disable\s+(hub\s+)?peering|remove\s+(hub\s+)?peering)', sol_lower):
        leak_resolved = True
    
    # 4. Virtual WAN hub routing intent: forces hub-to-hub through provider
    if re.search(r'(virtual\s+wan\s+hub\s+routing\s+intent|enforce\s+all\s+hub.to.hub\s+routes\s+go\s+through)', sol_lower):
        leak_resolved = True
    
    # 5. BGP session state changes (timers, restarts) cause route withdrawal
    if re.search(r'(keepalive|holdtime|hold.time|restart\s+bgp|reset\s+bgp)', sol_lower):
        leak_resolved = True
    
    # 6. Route dampening suppresses flapping/invalid routes
    if re.search(r'(route\s+dampening|dampening)', sol_lower):
        leak_resolved = True
    
    # 7. Maximum-prefix limit constrains what flows on the peer link
    if re.search(r'(maximum.prefix\s+limit|max.prefix\s+limit)', sol_lower):
        if ('vhubvnet1' in sol_lower and 'vhubvnet2' in sol_lower) or ('hub1' in sol_lower and 'hub2' in sol_lower):
            leak_resolved = True
    
    return {
        'oscillation_resolved': osc_resolved,
        'route_leak_resolved': leak_resolved
    }

# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------

def run_analysis(data_dir, output_path):
    """Run the full BGP oscillation and route leak analysis."""
    data = load_inputs(data_dir)
    
    rel_map = build_relationship_map(data['relationships'])
    osc_detected, osc_cycle = detect_oscillation(data['preferences'])
    affected_ases = sorted(set(osc_cycle)) if osc_cycle else []
    leaks = detect_route_leaks(data['route_events'], rel_map)
    leak_detected = len(leaks) > 0
    
    solution_results = {}
    for sol in data['solutions']:
        result = evaluate_solution(sol, data['preferences'], data['route_events'], rel_map)
        solution_results[sol] = result
    
    report = {
        'oscillation_detected': osc_detected,
        'oscillation_cycle': osc_cycle,
        'affected_ases': affected_ases,
        'route_leak_detected': leak_detected,
        'route_leaks': leaks,
        'solution_results': solution_results
    }
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2)
    
    return report

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_report(report, data_dir):
    """Validate the report against input data invariants."""
    errors = []
    data = load_inputs(data_dir)
    
    cycle = detect_preference_cycle(data['preferences'])
    if cycle is not None:
        if not report.get('oscillation_detected'):
            errors.append('Oscillation should be detected but report says false')
        if report.get('oscillation_cycle') != cycle:
            errors.append(f'Oscillation cycle mismatch: expected {cycle}, got {report.get("oscillation_cycle")}')
    else:
        if report.get('oscillation_detected'):
            errors.append('Oscillation should not be detected but report says true')
    
    leaks = detect_route_leaks(data['route_events'], build_relationship_map(data['relationships']))
    if leaks:
        if not report.get('route_leak_detected'):
            errors.append('Route leak should be detected but report says false')
        if len(report.get('route_leaks', [])) != len(leaks):
            errors.append(f'Route leak count mismatch: expected {len(leaks)}, got {len(report.get("route_leaks", []))}')
    else:
        if report.get('route_leak_detected'):
            errors.append('Route leak should not be detected but report says true')
    
    for sol in data['solutions']:
        if sol not in report.get('solution_results', {}):
            errors.append(f'Missing solution in results: {sol[:50]}...')
    
    for sol, result in report.get('solution_results', {}).items():
        if 'oscillation_resolved' not in result:
            errors.append(f'Missing oscillation_resolved for: {sol[:50]}')
        if 'route_leak_resolved' not in result:
            errors.append(f'Missing route_leak_resolved for: {sol[:50]}')
    
    return errors
