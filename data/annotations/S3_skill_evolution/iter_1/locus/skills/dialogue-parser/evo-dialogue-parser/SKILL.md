---
name: evo-dialogue-parser
description: Parse a branching-dialogue script into a validated JSON graph and a Graphviz dot visualization. Use when converting a dialogue or script text file made of record headers and transition lines into a node and edge graph with reachability and terminal-sentinel constraints.
---

# Dialogue Script Parser

Converts a branching-dialogue script into a directed graph and validates it.

## Input format

A script is a sequence of *records*. Each record starts with a header line
`[Id]` (the node id). The following content lines, up to the next header, are
the record's content:

- `Speaker: text -> Target`  => a **line** node (speaker is `Speaker`).
- `N. text -> Target`        => a **choice** node (speaker is empty); each
  numbered option becomes one outgoing edge.

The `-> Target` token is the transition. `Target` is either another declared
record id or an **external terminal sentinel** (an id that is referenced but
never declared, e.g. a generic end marker). A terminal sentinel is kept as an
edge target only; **no node is invented for it**. The first declared record is
the start node.

## Output format

`{"nodes": [{"id","text","speaker","type"}], "edges": [{"from","to","text"}]}`

- `type` is `"line"` or `"choice"`.
- `text` preserves the source wording but excludes the trailing `-> Target`.
- `edges` carry the per-option (or per-line) wording in `text`.

A `.dot` file renders declared nodes as boxes and terminal sentinels as point
nodes, with escaped labels.

## Constraints enforced by the validator

1. All declared nodes are reachable from the start node (over declared nodes;
   terminal sentinels are dead-ends).
2. Every non-terminal edge target resolves to exactly one declared node.
3. Multiple paths may lead to a terminal sentinel such as the end node.

## Usage (end-to-end)

Run this as a fresh agent. It parses, validates, writes both deliverables, and
re-validates the written JSON. Adapt the three paths to the current instance.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-dialogue-parser/scripts')
import utils

INPUT = '/app/script.txt'
JSON_OUT = '/app/dialogue.json'
DOT_OUT = '/app/dialogue.dot'

# End-to-end: parse + validate + write JSON and DOT (raises on invalid graph).
graph = utils.run_parser(INPUT, JSON_OUT, DOT_OUT)

# Re-open the deliverable and re-check the instruction-level invariants.
problems = utils.validate_output(JSON_OUT)
print('nodes:', len(graph['nodes']), 'edges:', len(graph['edges']))
print('terminal sentinels:', utils.terminal_targets(graph))
print('validation problems:', problems)
assert problems == [], problems
```

## Small testable functions (in `scripts/utils.py`)

- `parse_script(text) -> {nodes, edges}`: the core parser.
- `start_node(graph)`, `declared_ids(graph)`, `terminal_targets(graph)`.
- `reachable_ids(graph)`: reachability over declared nodes from the start node.
- `validate_graph(graph, require_reachability=True) -> [problems]`.
- `escape_dot_label(s)`, `to_dot(graph)`, `write_json(graph, path)`,
  `write_dot(graph, path)`.
- `run_parser(input_path, json_path, dot_path)`: end-to-end entry point.
- `validate_output(json_path)`: reopen + re-validate a written deliverable.

Import with the `sys.path.insert` pattern shown above (the skill directory uses
a hyphen, so it is not a valid dotted package name).

## Notes

- Duplicate ids are ignored (first occurrence wins).
- A record whose content is only a single `Speaker: ...` line is a `line` node;
  a record whose content is numbered options is a `choice` node.
- The parser preserves source text and processes the final record.
