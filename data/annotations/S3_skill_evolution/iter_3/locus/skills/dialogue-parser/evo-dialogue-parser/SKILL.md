---
name: evo-dialogue-parser
description: "Parse dialogue script text files into structured JSON graphs and Graphviz DOT visualizations. Use when the task involves converting branching dialogue scripts with NodeName headers, speaker lines, and numbered choices with arrow transitions into node and edge graph representations with validation for reachability and terminal sentinels."
---

# Dialogue Graph Parser

Parses dialogue scripts into structured JSON graphs and DOT visualizations.

## Input Format

Scripts use bracketed NodeName headers to declare nodes. Under each header:
- `Speaker: text` followed by an arrow and a target — a line node (single speaker, one transition)
- `1. text` followed by an arrow and a target — a choice option (numbered, part of a choice node)

Nodes with any numbered choice lines are type `"choice"`; all others are type `"line"`.

Terminal sentinels (like `End`) are edge targets that are NOT declared nodes. They appear as edge `to` values but are not in the `nodes` list.

## Output Format

JSON: `{"nodes": [{"id","text","speaker","type"}], "edges": [{"from","to","text"}]}`

DOT: Graphviz digraph with nodes (box for line, diamond for choice, ellipse for terminals) and labeled edges.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
from utils import parse_and_write, validate_output

# End-to-end: parse script, write JSON + DOT
graph = parse_and_write('/app/script.txt', '/app/dialogue.json', '/app/dialogue.dot')

# Validate the output
result = validate_output('/app/dialogue.json')
print(f"Valid: {result['valid']}, Errors: {result['errors']}")
```

## Functions

- `parse_script(text: str)` — Parse raw script text into a dict with nodes and edges.
- `validate_graph(graph: dict)` — Check reachability, edge target existence, and multi-path terminals.
- `generate_dot(graph: dict, output_path=None)` — Generate DOT visualization string.
- `parse_and_write(input_path, json_path, dot_path)` — End-to-end entry point.
- `validate_output(json_path)` — Reopen JSON and validate invariants.

## Validation Invariants

1. All nodes must be reachable from the first node (BFS/DFS).
2. All edge targets must resolve to a declared node, except terminal sentinels (undeclared targets like End).
3. Terminal sentinels must have multiple incoming edges (multiple paths can lead to them).

## DOT Label Escaping

Labels in DOT output are escaped: backslashes doubled, quotes escaped, newlines converted to literal backslash-n.
