---
name: evo-dialogue-parser
description: "Parse a branching dialogue script file into a structured JSON graph and Graphviz DOT visualization. Use when converting text-based dialogue scripts with [NodeName] sections, speaker lines, and numbered choices into a graph with nodes (line/choice types) and directed edges. Also use for validating graph reachability and edge target constraints."
---

# Dialogue Parser

Converts a branching dialogue script into a JSON graph and DOT visualization.

## Input Format

The script uses `[NodeName]` headers to declare nodes. Each node contains either:
- **Speaker line**: `Speaker: dialogue text -> TargetNode` (type: "line")
- **Numbered choices**: `N. choice text -> TargetNode` (type: "choice")

Terminal sentinels (like "End") may appear as edge targets without their own declared record.

## Output Format

JSON: `{"nodes": [{"id", "text", "speaker", "type"}], "edges": [{"from", "to", "text"}]}`
DOT: Graphviz directed graph with labeled nodes and edges.

## Constraints
1. All nodes must be reachable from the first node ("Start")
2. All edge targets must exist as declared nodes, except terminal sentinels
3. Multiple paths can lead to terminal sentinels

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
from utils import parse_script, validate_graph, generate_dot, write_outputs, run_pipeline

# End-to-end pipeline
result = run_pipeline('/app/script.txt', '/app/dialogue.json', '/app/dialogue.dot')
print(f"Nodes: {result['node_count']}, Edges: {result['edge_count']}")
print(f"Validation errors: {result['errors']}")

# Or step by step
with open('/app/script.txt') as f:
    text = f.read()
graph = parse_script(text)
errors = validate_graph(graph)
dot = generate_dot(graph)
```

## Key Functions

- `parse_script(text)`: Parse dialogue text into `{"nodes": [...], "edges": [...]}`
- `validate_graph(graph, start_id)`: Check reachability and edge target constraints
- `generate_dot(graph, start_id)`: Generate Graphviz DOT string
- `write_outputs(graph, json_path, dot_path, start_id)`: Write JSON + DOT files
- `run_pipeline(input_path, json_path, dot_path, start_id)`: Full end-to-end
