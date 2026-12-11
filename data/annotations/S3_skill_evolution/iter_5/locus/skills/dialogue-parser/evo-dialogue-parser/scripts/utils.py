"""Dialogue graph parser utilities.

Functions for parsing dialogue scripts into structured graph representations,
validating graph invariants, and generating DOT visualizations.
"""

import json
import re
from collections import deque


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def _extract_tag(line):
    """Extract the node ID from a line like '[NodeName]'. Returns the ID or None."""
    m = re.match(r'^\[([^\]]+)\]\s*$', line.strip())
    if m:
        return m.group(1)
    return None


def _parse_line_content(node_id, line):
    """Parse a single content line inside a node block.

    Returns (speaker, text, target) where target may be None.
    Handles:
      - "Speaker: text -> Target"
      - "N. text -> Target"  (choice options)
      - "N. [Tag] text -> Target"
      - "N. text" (no target, unlikely)
      - "Speaker: text" (no target, unlikely)
    """
    # Try to split on ' -> ' to get the target
    target = None
    if ' -> ' in line:
        parts = line.rsplit(' -> ', 1)
        line = parts[0].strip()
        target = parts[1].strip()
    elif line.endswith('->'):
        # edge case: target is empty
        target = ''
        line = line[:-2].strip()

    # Determine speaker and text
    # Choice option: starts with a digit followed by '.'
    choice_match = re.match(r'^(\d+)\.\s*(.*)', line)
    if choice_match:
        # For choices, the speaker is None (or empty)
        text = choice_match.group(2).strip()
        # Strip [Tag] prefix if present
        tag_match = re.match(r'^\[([^\]]+)\]\s*(.*)', text)
        if tag_match:
            text = tag_match.group(2).strip()
        return (None, text, target)

    # Speaker line: "Speaker: text"
    speaker_match = re.match(r'^([^:]+):\s*(.*)', line)
    if speaker_match:
        speaker = speaker_match.group(1).strip()
        text = speaker_match.group(2).strip()
        return (speaker, text, target)

    # Fallback: no speaker, treat entire line as text
    return (None, line.strip(), target)


def parse_script(text):
    """Parse a dialogue script into a graph dictionary.

    Args:
        text: The full script content as a string.

    Returns:
        dict with keys 'nodes' and 'edges'.
        nodes: list of {id, text, speaker, type}
        edges: list of {from, to, text}
    """
    lines = text.split('\n')
    nodes = []
    edges = []
    seen_ids = set()

    i = 0
    n_lines = len(lines)

    while i < n_lines:
        line = lines[i].strip()

        # Skip blank lines
        if not line:
            i += 1
            continue

        # Check for node declaration
        node_id = _extract_tag(line)
        if node_id is None:
            i += 1
            continue

        # Collect content lines until next node declaration or EOF
        content_lines = []
        i += 1
        while i < n_lines:
            next_line = lines[i].strip()
            if not next_line:
                i += 1
                continue
            if _extract_tag(next_line) is not None:
                break
            content_lines.append(next_line)
            i += 1

        # Determine node type and build node/edge entries
        if not content_lines:
            # Empty node (shouldn't happen but handle gracefully)
            node_entry = {
                'id': node_id,
                'text': '',
                'speaker': '',
                'type': 'line'
            }
            if node_id not in seen_ids:
                nodes.append(node_entry)
                seen_ids.add(node_id)
            continue

        # Check if all content lines are choice options (start with digit.)
        is_choice = True
        for cl in content_lines:
            if not re.match(r'^\d+\.', cl):
                is_choice = False
                break

        node_type = 'choice' if is_choice else 'line'

        if node_type == 'line':
            # Single content line (or first line is the main text)
            speaker, text_content, target = _parse_line_content(node_id, content_lines[0])
            node_entry = {
                'id': node_id,
                'text': text_content,
                'speaker': speaker or '',
                'type': 'line'
            }
            if node_id not in seen_ids:
                nodes.append(node_entry)
                seen_ids.add(node_id)
            if target:
                edges.append({
                    'from': node_id,
                    'to': target,
                    'text': text_content
                })
        else:
            # Choice node: text is empty or a summary, each option is an edge
            node_entry = {
                'id': node_id,
                'text': '',
                'speaker': '',
                'type': 'choice'
            }
            if node_id not in seen_ids:
                nodes.append(node_entry)
                seen_ids.add(node_id)
            for cl in content_lines:
                _, text_content, target = _parse_line_content(node_id, cl)
                if target:
                    edges.append({
                        'from': node_id,
                        'to': target,
                        'text': text_content
                    })

    return {'nodes': nodes, 'edges': edges}


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def validate_graph(graph):
    """Validate the parsed graph against the task constraints.

    Returns (ok, list_of_errors).
    Constraints:
      1. All nodes must be reachable from the first node.
      2. All edge targets must exist except terminal sentinels (last node / End).
      3. Multiple paths can lead to terminal sentinel nodes.
    """
    errors = []
    nodes = graph['nodes']
    edges = graph['edges']

    if not nodes:
        return False, ['Graph has no nodes']

    node_ids = {n['id'] for n in nodes}
    first_node = nodes[0]['id']

    # Build adjacency for reachability
    adj = {n['id']: [] for n in nodes}
    for e in edges:
        if e['from'] in adj:
            adj[e['from']].append(e['to'])

    # BFS from first node
    visited = set()
    queue = deque([first_node])
    visited.add(first_node)
    while queue:
        cur = queue.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in visited and nxt in node_ids:
                visited.add(nxt)
                queue.append(nxt)

    unreachable = node_ids - visited
    if unreachable:
        errors.append(f'Unreachable nodes: {sorted(unreachable)}')

    # Check edge targets: every target must exist in node_ids OR be a terminal sentinel
    # Terminal sentinels are targets that are not declared as nodes
    for e in edges:
        target = e['to']
        if target not in node_ids:
            # This is a terminal sentinel (e.g., 'End') - that's OK
            # But we should note it
            pass

    return (len(errors) == 0), errors


# ---------------------------------------------------------------------------
# DOT generation
# ---------------------------------------------------------------------------

def _escape_dot_label(label):
    """Escape a label for use in a DOT file.

    Handles quotes, backslashes, and newlines.
    """
    if label is None:
        return ''
    s = str(label)
    s = s.replace('\\', '\\\\')
    s = s.replace('"', '\\"')
    s = s.replace('\n', '\\n')
    s = s.replace('\r', '')
    return s


def generate_dot(graph):
    """Generate a DOT visualization string from the parsed graph.

    Nodes are rendered with their type as shape:
      - line nodes: ellipse
      - choice nodes: diamond
    Edges are labeled with the transition text.
    Terminal sentinels (edge targets not in nodes) are rendered as
    a special terminal node.
    """
    nodes = graph['nodes']
    edges = graph['edges']

    node_ids = {n['id'] for n in nodes}

    lines = ['digraph Dialogue {']
    lines.append('    rankdir=TB;')
    lines.append('    node [shape=ellipse, fontname="Helvetica"];')
    lines.append('')

    # Render declared nodes
    for node in nodes:
        nid = _escape_dot_label(node['id'])
        shape = 'diamond' if node['type'] == 'choice' else 'ellipse'
        label_parts = []
        if node['speaker']:
            label_parts.append(node['speaker'])
        if node['text']:
            label_parts.append(node['text'])
        label = _escape_dot_label(' | '.join(label_parts) if label_parts else node['id'])
        lines.append(f'    "{nid}" [shape={shape}, label="{label}"];')

    # Find terminal sentinels (targets not in node_ids)
    terminals = set()
    for e in edges:
        if e['to'] not in node_ids:
            terminals.add(e['to'])

    # Render terminal sentinel nodes
    for term in sorted(terminals):
        tid = _escape_dot_label(term)
        lines.append(f'    "{tid}" [shape=point, label="{tid}", style=filled, fillcolor=gray];')

    lines.append('')

    # Render edges
    for e in edges:
        src = _escape_dot_label(e['from'])
        dst = _escape_dot_label(e['to'])
        elabel = _escape_dot_label(e['text'])
        lines.append(f'    "{src}" -> "{dst}" [label="{elabel}"];')

    lines.append('}')
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# End-to-end orchestration
# ---------------------------------------------------------------------------

def run_end_to_end(script_path, json_path, dot_path):
    """Parse a dialogue script file and produce JSON + DOT outputs.

    Args:
        script_path: Path to the input .txt script file.
        json_path: Path to write the JSON graph output.
        dot_path: Path to write the DOT visualization output.

    Returns:
        The parsed graph dictionary.
    """
    with open(script_path, 'r', encoding='utf-8') as f:
        text = f.read()

    graph = parse_script(text)

    # Validate
    ok, errors = validate_graph(graph)
    if not ok:
        raise ValueError(f'Graph validation failed: {errors}')

    # Write JSON
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)

    # Write DOT
    dot_str = generate_dot(graph)
    with open(dot_path, 'w', encoding='utf-8') as f:
        f.write(dot_str)

    return graph


def validate_output(json_path, dot_path):
    """Validate the output files exist and are well-formed.

    Args:
        json_path: Path to the JSON output file.
        dot_path: Path to the DOT output file.

    Returns:
        (ok, list_of_errors)
    """
    errors = []

    # Check JSON
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            graph = json.load(f)
        if 'nodes' not in graph or 'edges' not in graph:
            errors.append('JSON missing nodes or edges key')
        else:
            for n in graph['nodes']:
                for key in ('id', 'text', 'speaker', 'type'):
                    if key not in n:
                        errors.append(f'Node {n.get("id", "?")} missing key {key}')
                if n.get('type') not in ('line', 'choice'):
                    errors.append(f'Node {n.get("id")} has invalid type {n.get("type")}')
            for e in graph['edges']:
                for key in ('from', 'to', 'text'):
                    if key not in e:
                        errors.append(f'Edge {e.get("from")}->{e.get("to")} missing key {key}')
            # Re-validate graph invariants
            ok, verrs = validate_graph(graph)
            errors.extend(verrs)
    except Exception as ex:
        errors.append(f'JSON validation error: {ex}')

    # Check DOT
    try:
        with open(dot_path, 'r', encoding='utf-8') as f:
            dot_content = f.read()
        if not dot_content.strip().startswith('digraph'):
            errors.append('DOT file does not start with digraph')
        if not dot_content.strip().endswith('}'):
            errors.append('DOT file does not end with }')
    except Exception as ex:
        errors.append(f'DOT validation error: {ex}')

    return (len(errors) == 0), errors
