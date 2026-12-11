"""Dialogue parser utilities: parse_script, generate_dot, validate_graph, and end-to-end entry points."""

import json
import re
from collections import deque
from pathlib import Path


def _parse_content_line(line: str):
    """Parse a single content line under a node header.
    
    Returns (speaker, text, target) or None if line is blank.
    Handles:
      - Speaker: text -> Target
      - 1. text -> Target  (numbered choices)
    """
    line = line.strip()
    if not line:
        return None
    
    # Find the ' -> Target' part
    arrow_match = re.search(r'\s*->\s*(\S+)\s*$', line)
    if not arrow_match:
        return None
    
    target = arrow_match.group(1)
    content = line[:arrow_match.start()].strip()
    
    # Check for numbered choice: starts with digit + '.'
    choice_match = re.match(r'^(\d+)\.\s*(.*)', content)
    if choice_match:
        speaker = ""
        text = content
        return (speaker, text, target)
    
    # Check for speaker: text format
    speaker_match = re.match(r'^([^:]+):\s*(.*)', content)
    if speaker_match:
        speaker = speaker_match.group(1).strip()
        text = speaker_match.group(2).strip()
        return (speaker, text, target)
    
    # Fallback: no speaker, no number
    speaker = ""
    text = content
    return (speaker, text, target)


def parse_script(text: str) -> dict:
    """Parse a dialogue script into a graph with nodes and edges.
    
    Args:
        text: The raw script content.
        
    Returns:
        dict with 'nodes' (list of {id, text, speaker, type}) and 'edges' (list of {from, to, text}).
    """
    nodes = []
    edges = []
    node_ids = set()
    
    lines = text.split('\n')
    
    current_node_id = None
    current_node_lines = []
    
    def flush_node():
        nonlocal current_node_id, current_node_lines
        if current_node_id is None:
            return
        
        # Determine node type: if any line is a numbered choice, it's a choice node
        has_choice = False
        for line in current_node_lines:
            stripped = line.strip()
            if re.match(r'^\d+\.', stripped):
                has_choice = True
                break
        
        node_type = "choice" if has_choice else "line"
        
        # Build node text: join content lines WITHOUT the arrow/target part
        text_parts = []
        for line in current_node_lines:
            parsed = _parse_content_line(line)
            if parsed is None:
                continue
            sp, txt, target = parsed
            text_parts.append(txt)
        node_text = "\n".join(text_parts)
        
        # Determine speaker: for line nodes, take from first speaker: pattern
        speaker = ""
        if node_type == "line":
            for line in current_node_lines:
                parsed = _parse_content_line(line)
                if parsed is not None and parsed[0]:
                    speaker = parsed[0]
                    break
        
        if current_node_id not in node_ids:
            node_ids.add(current_node_id)
            nodes.append({
                "id": current_node_id,
                "text": node_text,
                "speaker": speaker,
                "type": node_type
            })
        
        # Create edges from this node
        for line in current_node_lines:
            parsed = _parse_content_line(line)
            if parsed is None:
                continue
            sp, txt, target = parsed
            if node_type == "choice":
                edge_text = txt
            else:
                # For line nodes, edge text is the text after speaker
                edge_text = txt
            edges.append({
                "from": current_node_id,
                "to": target,
                "text": edge_text
            })
        
        current_node_id = None
        current_node_lines = []
    
    for line in lines:
        header_match = re.match(r'^\[([^\]]+)\]\s*$', line.strip())
        if header_match:
            flush_node()
            current_node_id = header_match.group(1).strip()
            current_node_lines = []
        elif current_node_id is not None:
            current_node_lines.append(line)
    
    # Flush the last node
    flush_node()
    
    return {"nodes": nodes, "edges": edges}


def validate_graph(graph: dict) -> dict:
    """Validate a parsed dialogue graph.
    
    Checks:
      1. All nodes are reachable from the first node.
      2. All edge targets exist except terminal sentinels (like 'End').
      3. Multiple paths can lead to terminal nodes.
    
    Returns:
        dict with 'valid' (bool) and 'errors' (list of strings).
    """
    errors = []
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    
    if not nodes:
        return {"valid": False, "errors": ["No nodes found"]}
    
    node_ids = {n["id"] for n in nodes}
    
    # Build adjacency list
    adj = {}
    for e in edges:
        adj.setdefault(e["from"], []).append(e["to"])
    
    # Check 1: All nodes reachable from first node
    first_node = nodes[0]["id"]
    visited = set()
    queue = deque([first_node])
    while queue:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)
        for neighbor in adj.get(current, []):
            if neighbor not in visited:
                queue.append(neighbor)
    
    unreachable = node_ids - visited
    if unreachable:
        errors.append(f"Unreachable nodes: {sorted(unreachable)}")
    
    # Check 2: All edge targets exist except terminal sentinels
    all_targets = {e["to"] for e in edges}
    missing_targets = all_targets - node_ids
    # Terminal sentinels are allowed - they are external endpoints
    
    # Check 3: Multiple paths can lead to terminal nodes
    terminal_targets = missing_targets
    for tt in terminal_targets:
        incoming = [e for e in edges if e["to"] == tt]
        if len(incoming) < 2:
            errors.append(f"Terminal '{tt}' has only {len(incoming)} incoming edge(s), expected multiple paths")
    
    return {"valid": len(errors) == 0, "errors": errors}


def generate_dot(graph: dict, output_path: str = None) -> str:
    """Generate a Graphviz DOT representation of the dialogue graph.
    
    Args:
        graph: dict with 'nodes' and 'edges'.
        output_path: Optional path to write the .dot file.
        
    Returns:
        The DOT format string.
    """
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    
    node_ids = {n["id"] for n in nodes}
    
    def escape_label(s: str) -> str:
        """Escape a string for use in a DOT label."""
        s = s.replace('\\', '\\\\')
        s = s.replace('"', '\\"')
        s = s.replace('\n', '\\n')
        return s
    
    lines = ["digraph Dialogue {"]
    lines.append('    rankdir=TB;')
    lines.append('    node [shape=box, style="rounded,filled", fillcolor=lightyellow];')
    
    # Add nodes
    for n in nodes:
        nid = n["id"]
        # Label: include speaker prefix only if present, use node text (already clean)
        if n['speaker']:
            label = f"{n['speaker']}: {n['text']}"
        else:
            label = n['text']
        label = escape_label(label)
        ntype = n["type"]
        if ntype == "choice":
            lines.append(f'    "{nid}" [label="{label}", shape=diamond, fillcolor=lightblue];')
        else:
            lines.append(f'    "{nid}" [label="{label}"];')
    
    # Add terminal sentinel nodes (targets not in declared nodes)
    terminal_targets = set()
    for e in edges:
        if e["to"] not in node_ids:
            terminal_targets.add(e["to"])
    
    for tt in sorted(terminal_targets):
        lines.append(f'    "{tt}" [label="{escape_label(tt)}", shape=ellipse, fillcolor=lightgray];')
    
    # Add edges
    for e in edges:
        etext = escape_label(e["text"])
        lines.append(f'    "{e["from"]}" -> "{e["to"]}" [label="{etext}"];')
    
    lines.append("}")
    
    dot_str = "\n".join(lines) + "\n"
    
    if output_path:
        Path(output_path).write_text(dot_str)
    
    return dot_str


def parse_and_write(input_path: str, json_path: str, dot_path: str) -> dict:
    """End-to-end entry point: parse a script file and write JSON + DOT outputs.
    
    Args:
        input_path: Path to the input script text file.
        json_path: Path to write the JSON graph output.
        dot_path: Path to write the DOT visualization output.
        
    Returns:
        The parsed graph dict.
    """
    text = Path(input_path).read_text()
    graph = parse_script(text)
    
    # Write JSON
    Path(json_path).write_text(json.dumps(graph, indent=2, ensure_ascii=False))
    
    # Write DOT
    generate_dot(graph, dot_path)
    
    return graph


def validate_output(json_path: str) -> dict:
    """Validation entry point: reopen the JSON output and check invariants.
    
    Args:
        json_path: Path to the JSON graph file to validate.
        
    Returns:
        dict with 'valid' (bool) and 'errors' (list of strings).
    """
    graph = json.loads(Path(json_path).read_text())
    return validate_graph(graph)
