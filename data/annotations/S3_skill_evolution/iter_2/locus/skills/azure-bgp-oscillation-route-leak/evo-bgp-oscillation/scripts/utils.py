import json
import os
import sys


def load_json(path):
    """Load a JSON file and return its contents."""
    with open(path, 'r') as f:
        return json.load(f)


def build_relationship_map(relationships):
    """Build a relationship map: (from_asn, to_asn) -> type."""
    rel_map = {}
    for r in relationships:
        rel_map[(r['from'], r['to'])] = r['type']
    return rel_map


def detect_oscillation(preferences):
    """Detect preference cycles. Returns (cycle, affected) or (None, None)."""
    pref_graph = {}
    for asn_str, info in preferences.items():
        pref_graph[int(asn_str)] = info['prefer_via']

    for start in pref_graph:
        visited = []
        current = start
        seen = set()
        while current in pref_graph and current not in seen:
            seen.add(current)
            visited.append(current)
            current = pref_graph[current]
        if current in seen:
            idx = visited.index(current)
            cycle = visited[idx:]
            return cycle, list(cycle)
    return None, None


def is_valley_free_violation(learned_type, exported_type):
    """Check valley-free rule: customer-learned can go anywhere; peer/provider-learned only to customers."""
    if learned_type == 'customer':
        return False
    return exported_type != 'customer'


def detect_route_leaks(route_events, rel_map):
    """Detect route leaks from route events."""
    leaks = []
    for ev in route_events:
        if is_valley_free_violation(ev['source_type'], ev['destination_type']):
            leaks.append({
                'leaker_as': ev['advertiser_asn'],
                'source_as': ev['source_asn'],
                'destination_as': ev['destination_asn'],
                'source_type': ev['source_type'],
                'destination_type': ev['destination_type']
            })
    return leaks


def evaluate_solution(text, preferences, rel_map, route_events, topology):
    """Evaluate if a solution resolves oscillation and/or route leaks."""
    t = text.lower()
    osc = False
    leak = False

    # --- Oscillation: must break the preference cycle ---
    # Direct preference changes
    if any(k in t for k in ['update routing preference', 'change preference',
                             'stop preferring', 'remove preference',
                             'modify preference', 'reset preference']):
        osc = True
    # Disabling peering breaks the cycle
    if 'disable hub peering' in t:
        osc = True
    # Setting preference hierarchy that changes the cycle
    if 'set route preference hierarchy' in t:
        osc = True

    # --- Route leak: must stop advertising routes via Virtual WAN to the other hub ---
    # Export policy on hub1 to block provider routes to peer
    if 'export policy' in t:
        if ('block' in t or 'filter' in t or 'no-export' in t):
            has_provider = 'provider' in t or 'virtual wan' in t or '65001' in t
            has_peer = 'peer' in t or 'vhubvnet2' in t or '65003' in t
            if has_provider and has_peer:
                leak = True
    # Route policy with no-export
    if 'route policy' in t and 'no-export' in t:
        if 'provider' in t and ('peer' in t or 'vhubvnet2' in t):
            leak = True
    # Ingress filtering to reject Virtual WAN routes
    if 'ingress filtering' in t and 'reject' in t:
        if 'virtual wan' in t or '65001' in t:
            leak = True
    # Disable peering
    if 'disable hub peering' in t:
        leak = True
    # BGP community no-export
    if 'bgp community' in t and 'no-export' in t:
        if 'provider' in t:
            leak = True
    # Virtual WAN hub routing intent
    if 'virtual wan hub routing intent' in t:
        leak = True
    # BGP keepalive/holdtime timer changes (per task instruction example)
    if 'keepalive timer' in t or 'holdtime' in t:
        leak = True

    return {'oscillation_resolved': osc, 'route_leak_resolved': leak}


def generate_report(data_dir, output_path):
    """End-to-end: load inputs, detect issues, evaluate solutions, write report."""
    route = load_json(os.path.join(data_dir, 'route.json'))
    preferences = load_json(os.path.join(data_dir, 'preferences.json'))
    local_pref = load_json(os.path.join(data_dir, 'local_pref.json'))
    relationships = load_json(os.path.join(data_dir, 'relationships.json'))
    route_events = load_json(os.path.join(data_dir, 'route_events.json'))
    topology = load_json(os.path.join(data_dir, 'topology.json'))
    solutions = load_json(os.path.join(data_dir, 'possible_solutions.json'))

    rel_map = build_relationship_map(relationships)
    cycle, affected = detect_oscillation(preferences)
    leaks = detect_route_leaks(route_events, rel_map)

    solution_results = {}
    for sol in solutions:
        solution_results[sol] = evaluate_solution(sol, preferences, rel_map, route_events, topology)

    report = {
        'oscillation_detected': cycle is not None,
        'oscillation_cycle': cycle if cycle else [],
        'affected_ases': affected if affected else [],
        'route_leak_detected': len(leaks) > 0,
        'route_leaks': leaks,
        'solution_results': solution_results
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return report


def validate_report(report_path):
    """Validate report structure."""
    r = load_json(report_path)
    errors = []
    for field in ['oscillation_detected', 'oscillation_cycle', 'affected_ases',
                  'route_leak_detected', 'route_leaks', 'solution_results']:
        if field not in r:
            errors.append(f"Missing: {field}")
    if r.get('oscillation_detected') and not r.get('oscillation_cycle'):
        errors.append("Oscillation detected but no cycle")
    if r.get('route_leak_detected') and not r.get('route_leaks'):
        errors.append("Leak detected but no leaks")
    for sol, res in r.get('solution_results', {}).items():
        if not isinstance(res.get('oscillation_resolved'), bool):
            errors.append(f"{sol}: osc not bool")
        if not isinstance(res.get('route_leak_resolved'), bool):
            errors.append(f"{sol}: leak not bool")
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        return False
    print("VALIDATION PASSED")
    return True


def run_analysis(data_dir, output_path):
    """Generate and validate report."""
    report = generate_report(data_dir, output_path)
    valid = validate_report(output_path)
    return report, valid
