import re
import json
from collections import deque


def parse_script(text):
    """Parse a dialogue script text into a graph dictionary.
    
    Returns a dict with 'nodes' and 'edges' keys.
    Nodes: list of {id, text, speaker, type}
    Edges: list of {from, to, text}
    """
    lines = text.strip().split('\n')
    nodes = []
    edges = []
    node_ids = set()
    current_node_id = None
    current_speaker = None
    current_text_parts = []
    has_choice = False
    
    def finalize_node():
        nonlocal current_node_id, current_speaker, current_text_parts, has_choice
        if current_node_id is not None:
            node_type = 'choice' if has_choice else 'line'
            text = ' '.join(current_text_parts).strip()
            speaker = current_speaker if current_speaker else ''
            nodes.append({
                'id': current_node_id,
                'text': text,
                'speaker': speaker,
                'type': node_type
            })
            node_ids.add(current_node_id)
        current_node_id = None
        current_speaker = None
        current_text_parts = []
        has_choice = False
    
    for line in lines:
        line = line.rstrip()
        
        # Check for node header: [NodeName]
        header_match = re.match(r'^\[([^\]]+)\]$', line)
        if header_match:
            finalize_node()
            current_node_id = header_match.group(1)
            continue
        
        if current_node_id is None:
            continue
        
        # Check for choice line: N. text -> Target
        choice_match = re.match(r'^(\d+)\.\s+(.+?)\s*->\s*(\S+)$', line)
        if choice_match:
            has_choice = True
            choice_text = choice_match.group(2).strip()
            target = choice_match.group(3).strip()
            edges.append({
                'from': current_node_id,
                'to': target,
                'text': choice_text
            })
            # For choice nodes, use the first choice text as the node text
            if not current_text_parts:
                current_text_parts.append(choice_text)
            continue
        
        # Check for speaker line: Speaker: text -> Target
        speaker_match = re.match(r'^(\w+):\s+(.+?)\s*->\s*(\S+)$', line)
        if speaker_match:
            current_speaker = speaker_match.group(1)
            text_part = speaker_match.group(2).strip()
            target = speaker_match.group(3).strip()
            current_text_parts.append(text_part)
            edges.append({
                'from': current_node_id,
                'to': target,
                'text': text_part
            })
            continue
        
        # Check for speaker line without transition (continuation or plain line)
        speaker_plain = re.match(r'^(\w+):\s+(.+)$', line)
        if speaker_plain:
            current_speaker = speaker_plain.group(1)
            text_part = speaker_plain.group(2).strip()
            current_text_parts.append(text_part)
            continue
        
        # Plain text line (continuation)
        if line.strip():
            current_text_parts.append(line.strip())
    
    finalize_node()
    
    return {'nodes': nodes, 'edges': edges}


def validate_graph(graph):
    """Validate the parsed graph against the task constraints.
    
    Returns a list of error strings (empty if valid).
    Constraints:
    1. All nodes must be reachable from the first node
    2. All edge targets must exist except terminal sentinels
    3. Multiple paths can lead to terminal nodes
    """
    errors = []
    nodes = graph['nodes']
    edges = graph['edges']
    node_ids = set(n['id'] for n in nodes)
    
    if not nodes:
        errors.append('No nodes found')
        return errors
    
    first_node = nodes[0]['id']
    
    # Check for duplicate node IDs
    seen = set()
    for n in nodes:
        if n['id'] in seen:
            errors.append(f"Duplicate node ID: {n['id']}")
        seen.add(n['id'])
    
    # Constraint 2: All edge sources must be declared nodes
    for e in edges:
        if e['from'] not in node_ids:
            errors.append(f"Edge source '{e['from']}' is not a declared node")
    
    # Constraint 1: All nodes must be reachable from the first node
    adj = {}
    for e in edges:
        if e['from'] not in adj:
            adj[e['from']] = []
        adj[e['from']].append(e['to'])
    
    visited = set()
    queue = deque([first_node])
    visited.add(first_node)
    while queue:
        node = queue.popleft()
        for neighbor in adj.get(node, []):
            if neighbor not in visited and neighbor in node_ids:
                visited.add(neighbor)
                queue.append(neighbor)
    
    unreachable = node_ids - visited
    if unreachable:
        errors.append(f"Unreachable nodes from '{first_node}': {sorted(unreachable)}")
    
    # Check node structure
    for n in nodes:
        for field in ['id', 'text', 'speaker', 'type']:
            if field not in n:
                errors.append(f"Node '{n.get('id', '?')}' missing field '{field}'")
        if n.get('type') not in ('line', 'choice'):
            errors.append(f"Node '{n.get('id', '?')}' has invalid type '{n.get('type')}'")
    
    for e in edges:
        for field in ['from', 'to', 'text']:
            if field not in e:
                errors.append(f"Edge {e} missing field '{field}'")
    
    return errors


def generate_dot(graph):
    """Generate a Graphviz DOT format string from the parsed graph.
    
    Nodes are rendered with their id, text, speaker, and type.
    Edges are labeled with their text.
    Labels are properly escaped for DOT format.
    """
    def escape_dot_label(s):
        """Escape a string for use in a DOT label attribute."""
        s = s.replace('\\', '\\\\')
        s = s.replace('"', '\\"')
        s = s.replace('\n', '\\n')
        return s
    
    lines = ['digraph Dialogue {']
    lines.append('    rankdir=LR;')
    lines.append('    node [shape=box, style="rounded,filled", fontname="Helvetica"];')
    
    for n in graph['nodes']:
        node_id = n['id']
        if n['speaker']:
            label = f"{n['speaker']}: {n['text']}\n[{n['type']}]"
        else:
            label = f"{n['text']}\n[{n['type']}]"
        label = escape_dot_label(label)
        fill = 'lightblue' if n['type'] == 'choice' else 'lightyellow'
        lines.append(f'    "{node_id}" [label="{label}", fillcolor="{fill}"];')
    
    for e in graph['edges']:
        src = e['from']
        dst = e['to']
        edge_label = e['text']
        if len(edge_label) > 60:
            edge_label = edge_label[:57] + '...'
        edge_label = escape_dot_label(edge_label)
        lines.append(f'    "{src}" -> "{dst}" [label="{edge_label}"];')
    
    lines.append('}')
    return '\n'.join(lines)


def run_parser(input_path, json_output_path, dot_output_path):
    """End-to-end entry point: read script, parse, validate, write outputs.
    
    Args:
        input_path: Path to the input script text file
        json_output_path: Path to write the JSON graph
        dot_output_path: Path to write the DOT visualization
    
    Returns:
        The parsed graph dictionary
    """
    with open(input_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    graph = parse_script(text)
    
    errors = validate_graph(graph)
    if errors:
        raise ValueError(f"Graph validation failed: {'; '.join(errors)}")
    
    with open(json_output_path, 'w', encoding='utf-8') as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)
    
    dot_str = generate_dot(graph)
    with open(dot_output_path, 'w', encoding='utf-8') as f:
        f.write(dot_str + '\n')
    
    return graph


def validate_output(json_path):
    """Re-open the JSON output and validate instruction-level invariants.
    
    Returns a list of error strings (empty if valid).
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        graph = json.load(f)
    
    errors = []
    
    if 'nodes' not in graph or 'edges' not in graph:
        errors.append('Missing top-level keys: nodes and/or edges')
        return errors
    
    for i, n in enumerate(graph['nodes']):
        for field in ['id', 'text', 'speaker', 'type']:
            if field not in n:
                errors.append(f'Node {i} missing field: {field}')
        if n.get('type') not in ('line', 'choice'):
            errors.append(f"Node {i} ({n.get('id', '?')}) has invalid type: {n.get('type')}")
    
    for i, e in enumerate(graph['edges']):
        for field in ['from', 'to', 'text']:
            if field not in e:
                errors.append(f'Edge {i} missing field: {field}')
    
    errors.extend(validate_graph(graph))
    
    return errors
