---
name: evo-dialogue-parser
description: "Parse a dialogue script text file into a structured JSON graph (nodes/edges) and DOT visualization. Use when converting branching dialogue scripts with NodeName declarations, speaker lines, choice options, and arrow transitions into validated graph outputs."
---

# Dialogue Graph Parser

Parses a text-based dialogue script into a directed graph with nodes and edges,
validates graph invariants, and generates a DOT visualization.

## Input Format

- Node declarations: `[NodeName]`
- Line nodes: `Speaker: text -> Target`
- Choice nodes: numbered options `1. text -> Target`, `2. [Tag] text -> Target`
- Terminal sentinels (e.g., `End`): edge targets only, NOT graph nodes

## Output Format

- JSON: `{"nodes": [{"id","text","speaker","type"}], "edges": [{"from","to","text"}]}`
- DOT: `digraph` with ellipse (line) and diamond (choice) nodes, labeled edges

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
from utils import run_end_to_end, validate_output, parse_script

# End-to-end: parse script, write JSON + DOT, validate
graph = run_end_to_end('/app/script.txt', '/app/dialogue.json', '/app/dialogue.dot')

# Validate outputs
ok, errors = validate_output('/app/dialogue.json', '/app/dialogue.dot')
if not ok:
    print(f'Validation errors: {errors}')
else:
    print(f'Parsed {len(graph["nodes"])} nodes, {len(graph["edges"])} edges')
```

## Key Functions

- `parse_script(text)` - Parse dialogue text into `{nodes, edges}` dict
- `validate_graph(graph)` - Check reachability and edge target resolution
- `generate_dot(graph)` - Produce DOT visualization string
- `run_end_to_end(script_path, json_path, dot_path)` - Full pipeline
- `validate_output(json_path, dot_path)` - Validate output files

## Invariants

1. All nodes reachable from the first node
2. Edge targets must be declared nodes OR terminal sentinels
3. Terminal sentinels are NOT added as graph nodes
4. Node types: `line` (single speaker line) or `choice` (numbered options)
5. DOT labels are escaped for special characters
