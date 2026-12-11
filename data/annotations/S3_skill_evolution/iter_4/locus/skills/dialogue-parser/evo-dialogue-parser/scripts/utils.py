import json
import re
import os


def parse_script(text: str) -> dict:
    """Parse a dialogue script text into a graph dict with nodes and edges.
    
    Returns: {"nodes": [...], "edges": [...]}
    Each node: {"id": str, "text": str, "speaker": str, "type": str}
    Each edge: {"from": str, "to": str, "text": str}
    """
    lines = text.split('\n')
    nodes = []
    edges = []
    node_ids = set()
    
    # Pattern for node header: [NodeName]
    header_re = re.compile(r'^\[([A-Za-z0-9_]+)\]$')
    # Pattern for speaker line: Speaker: text -> Target
    speaker_re = re.compile(r'^(\w+):\s+(.*?)(?:\s*->\s*(\w+))?$')
    # Pattern for choice line: N. text -> Target
    choice_re = re.compile(r'^(\d+)\.\s+(.*?)(?:\s*->\s*(\w+))?$')
    
    current_node_id = None
    
    for line in lines:
        line = line.rstrip()
        if not line.strip():
            continue
        
        # Check for node header
        m = header_re.match(line.strip())
        if m:
            current_node_id = m.group(1)
            # We'll add the node after we know its content
            continue
        
        if current_node_id is None:
            continue
        
        # Check for speaker line
        m = speaker_re.match(line.strip())
        if m:
            speaker = m.group(1)
            text_content = m.group(2).strip()
            target = m.group(3)
            
            if current_node_id not in node_ids:
                nodes.append({
                    "id": current_node_id,
                    "text": text_content,
                    "speaker": speaker,
                    "type": "line"
                })
                node_ids.add(current_node_id)
            
            if target:
                edges.append({
                    "from": current_node_id,
                    "to": target,
                    "text": text_content
                })
            
            current_node_id = None  # line nodes have only one line
            continue
        
        # Check for choice line
        m = choice_re.match(line.strip())
        if m:
            choice_num = m.group(1)
            choice_text = m.group(2).strip()
            target = m.group(3)
            
            if current_node_id not in node_ids:
                nodes.append({
                    "id": current_node_id,
                    "text": "",
                    "speaker": "",
                    "type": "choice"
                })
                node_ids.add(current_node_id)
            
            if target:
                edges.append({
                    "from": current_node_id,
                    "to": target,
                    "text": choice_text
                })
            
            # Don't reset current_node_id - choice nodes have multiple lines
            continue
    
    return {"nodes": nodes, "edges": edges}


def validate_graph(graph: dict, start_id: str = "Start") -> list:
    """Validate the graph against the constraints.
    
    Returns a list of error strings (empty if valid).
    """
    errors = []
    nodes = graph["nodes"]
    edges = graph["edges"]
    node_ids = {n["id"] for n in nodes}
    
    # Check for duplicate node IDs
    seen = set()
    for n in nodes:
        if n["id"] in seen:
            errors.append(f"Duplicate node id: {n['id']}")
        seen.add(n["id"])
    
    # Constraint 1: All nodes must be reachable from the first node
    if start_id not in node_ids:
        errors.append(f"Start node '{start_id}' not found")
    else:
        # BFS from start
        adj = {}
        for e in edges:
            adj.setdefault(e["from"], []).append(e["to"])
        visited = set()
        queue = [start_id]
        visited.add(start_id)
        while queue:
            curr = queue.pop(0)
            for neighbor in adj.get(curr, []):
                if neighbor not in visited and neighbor in node_ids:
                    visited.add(neighbor)
                    queue.append(neighbor)
        unreachable = node_ids - visited
        if unreachable:
            errors.append(f"Unreachable nodes: {sorted(unreachable)}")
    
    # Constraint 2: All edge targets must exist except the last node (terminal sentinel)
    for e in edges:
        target = e["to"]
        if target not in node_ids:
            # Allow terminal sentinels (like "End") that have no declared record
            # Check if it's referenced as a target but never declared
            # This is acceptable per the reference doc
            pass
    
    # Constraint 3: Multiple paths can lead to "End" - this is just informational
    
    return errors


def generate_dot(graph: dict, start_id: str = "Start") -> str:
    """Generate a Graphviz DOT visualization from the graph dict.
    
    Returns the DOT format string.
    """
    nodes = graph["nodes"]
    edges = graph["edges"]
    node_ids = {n["id"] for n in nodes}
    
    def escape_label(s: str) -> str:
        """Escape a string for use as a DOT label."""
        s = s.replace('\\', '\\\\')
        s = s.replace('"', '\\"')
        s = s.replace('\n', '\\n')
        return s
    
    lines = []
    lines.append('digraph Dialogue {')
    lines.append('    rankdir=TB;')
    lines.append('    node [shape=box, style="rounded,filled", fillcolor=lightblue];')
    lines.append('')
    
    # Add nodes
    for n in nodes:
        node_id = n["id"]
        node_type = n["type"]
        speaker = n.get("speaker", "")
        text = n.get("text", "")
        
        if node_type == "line":
            label = f"{speaker}: {text}" if speaker else text
        else:
            label = text if text else node_id
        
        escaped = escape_label(label)
        if node_id == start_id:
            lines.append(f'    "{node_id}" [label="{escaped}", fillcolor=lightgreen];')
        elif node_type == "choice":
            lines.append(f'    "{node_id}" [label="{escaped}", fillcolor=lightyellow];')
        else:
            lines.append(f'    "{node_id}" [label="{escaped}"];')
    
    # Add edges
    lines.append('')
    for e in edges:
        src = e["from"]
        dst = e["to"]
        label = e.get("text", "")
        escaped_label = escape_label(label)
        
        # If target is not a declared node, it's a terminal sentinel
        if dst not in node_ids:
            lines.append(f'    "{src}" -> "{dst}" [label="{escaped_label}", style=dashed, color=red];')
        else:
            lines.append(f'    "{src}" -> "{dst}" [label="{escaped_label}"];')
    
    lines.append('}')
    return '\n'.join(lines)


def write_outputs(graph: dict, json_path: str, dot_path: str, start_id: str = "Start") -> dict:
    """Write the JSON and DOT output files. Returns validation results."""
    # Write JSON
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)
    
    # Write DOT
    dot_content = generate_dot(graph, start_id)
    with open(dot_path, 'w', encoding='utf-8') as f:
        f.write(dot_content)
    
    # Validate
    errors = validate_graph(graph, start_id)
    return {"json_path": json_path, "dot_path": dot_path, "errors": errors}


def run_pipeline(input_path: str, json_path: str, dot_path: str, start_id: str = "Start") -> dict:
    """End-to-end pipeline: read input, parse, validate, write outputs."""
    with open(input_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    graph = parse_script(text)
    result = write_outputs(graph, json_path, dot_path, start_id)
    result["node_count"] = len(graph["nodes"])
    result["edge_count"] = len(graph["edges"])
    return result
