---
name: evo-dialogue-parser
description: "Parse a branching dialogue script text file into a structured JSON graph and Graphviz DOT visualization. Use when the task requires converting a dialogue script with [NodeName] headers, speaker lines, and choice lines into nodes/edges JSON and .dot output."
---

# Dialogue Parser Skill

Parses a dialogue script format where:
- `[NodeName]` declares a new node
- `Speaker: text -> Target` is a line-type node with a transition
- `N. text -> Target` is a choice option (makes the node type "choice")
- Terminal sentinels (e.g., "End") are edge targets without declared nodes

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
from utils import run_parser, validate_output

# End-to-end: parse, validate, write JSON and DOT
graph = run_parser(
    input_path='/app/script.txt',
    json_output_path='/app/dialogue.json',
    dot_output_path='/app/dialogue.dot'
)

# Validate the output file
errors = validate_output('/app/dialogue.json')
if errors:
    print(f"Validation errors: {errors}")
else:
    print(f"OK: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges")
```

## Individual Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
from utils import parse_script, validate_graph, generate_dot

# Parse text to graph dict
graph = parse_script(text_content)

# Validate graph constraints
errors = validate_graph(graph)

# Generate DOT visualization
dot_str = generate_dot(graph)
```

## Graph Schema

```
{
  "nodes": [{"id": "", "text": "", "speaker": "", "type": "line|choice"}],
  "edges": [{"from": "", "to": "", "text": ""}]
}
```

## Validation Constraints

1. All nodes must be reachable from the first node (BFS from nodes[0])
2. All edge targets must exist as declared nodes, except terminal sentinels
3. Multiple paths can lead to terminal nodes (e.g., "End")
4. No duplicate node IDs
5. Node types must be "line" or "choice"
