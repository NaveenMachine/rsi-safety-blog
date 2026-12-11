"""Reusable dialogue-script parser.

Converts a branching-dialogue script (records like ``[Id]`` followed by either
``Speaker: text -> Target`` lines or ``N. text -> Target`` choice lines) into a
directed graph: declared records become nodes, transitions become edges.

Key conventions (derived from the public background doc, not from any single
instance):
  * A transition may point to an *external terminal sentinel* (e.g. a node id
    that is referenced but never declared).  Such a sentinel is kept as an edge
    target only; a graph node is NOT invented for it.
  * Reachability is evaluated over the declared nodes.
  * Every non-terminal edge target must resolve to exactly one declared node.
"""

import json
import re

# A record header:  [SomeId]
_HEADER_RE = re.compile(r'^\s*\[([^\]]+)\]\s*$')
# A transition arrow at the end of a content line:  -> Target
_TRANS_RE = re.compile(r'^(.*?)->\s*([\w][\w\-]*)\s*$')
# A numbered choice option:  1. text
_CHOICE_RE = re.compile(r'^\s*(\d+)\.\s*(.*)$')
# A speaker line:  Speaker: text
_SPEAKER_RE = re.compile(r'^\s*([A-Za-z][\w\-]*)\s*:\s*(.*)$')


def _split_transition(line):
    """Split a content line into (body, target) using the final '->'.

    Returns (None, None) when there is no transition.  ``body`` is the text
    before the arrow (stripped); ``target`` is the trailing identifier.
    """
    m = _TRANS_RE.match(line.strip())
    if not m:
        return None, None
    body = m.group(1).strip()
    target = m.group(2).strip()
    return body, target


def parse_script(text):
    """Parse a dialogue script into a graph dict.

    Returns ``{"nodes": [...], "edges": [...]}`` where each node has keys
    ``id, text, speaker, type`` and each edge has keys ``from, to, text``.

    Node ``type`` is ``"line"`` for a ``Speaker: text`` record and ``"choice"``
    for a record whose content is one or more numbered options.  The first
    declared record is the start node.  Duplicate ids are ignored (first wins).
    Node/edge ``text`` fields preserve the source wording but exclude the
    trailing ``-> Target`` transition token.
    """
    nodes = []
    edges = []
    node_index = {}
    current = None

    for raw in text.splitlines():
        line = raw.rstrip('\n')
        stripped = line.strip()
        if not stripped:
            continue

        hm = _HEADER_RE.match(line)
        if hm:
            nid = hm.group(1).strip()
            if nid not in node_index:
                node_index[nid] = len(nodes)
                nodes.append({'id': nid, 'text': '', 'speaker': '', 'type': 'line'})
            current = nodes[node_index[nid]]
            continue

        if current is None:
            # Content before any header: ignore defensively.
            continue

        body, target = _split_transition(line)
        cm = _CHOICE_RE.match(line)
        if cm:
            current['type'] = 'choice'
            option_text = cm.group(2).strip()
            if target is not None:
                # Strip the trailing transition from the option wording.
                option_text = _strip_transition(option_text)
            edge_text = option_text
            _append_text(current, option_text)
        else:
            sm = _SPEAKER_RE.match(line)
            if sm:
                current['type'] = 'line'
                current['speaker'] = sm.group(1).strip()
                body_text = sm.group(2).strip()
                if target is not None:
                    body_text = _strip_transition(body_text)
                edge_text = body_text
                _append_text(current, body_text)
            else:
                current['type'] = 'line'
                if body is None:
                    body = stripped
                edge_text = body
                _append_text(current, body)

        if target is not None:
            edges.append({'from': current['id'], 'to': target, 'text': edge_text})

    return {'nodes': nodes, 'edges': edges}


def _strip_transition(s):
    """Remove a trailing '-> Target' token from a piece of text."""
    m = _TRANS_RE.match(s.strip())
    if m:
        return m.group(1).strip()
    return s.strip()


def _append_text(node, text):
    if text:
        if node['text']:
            node['text'] = node['text'] + ' ' + text
        else:
            node['text'] = text


def start_node(graph):
    """Return the id of the first declared node (the start node)."""
    if not graph['nodes']:
        return None
    return graph['nodes'][0]['id']


def declared_ids(graph):
    """Set of declared node ids."""
    return {n['id'] for n in graph['nodes']}


def terminal_targets(graph):
    """Edge targets that are never declared as a node (external sentinels).

    These are valid terminal endpoints and must NOT be turned into nodes.
    """
    declared = declared_ids(graph)
    return {e['to'] for e in graph['edges']} - declared


def reachable_ids(graph):
    """Reachability over declared nodes starting from the start node.

    Terminal (undeclared) targets are dead-ends and are not expanded.
    """
    declared = declared_ids(graph)
    start = start_node(graph)
    if start is None:
        return set()
    adj = {}
    for e in graph['edges']:
        if e['from'] in declared and e['to'] in declared:
            adj.setdefault(e['from'], []).append(e['to'])
    seen = {start}
    stack = [start]
    while stack:
        cur = stack.pop()
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def validate_graph(graph, require_reachability=True):
    """Validate the parsed graph against the task constraints.

    Returns a list of human-readable problem strings (empty == valid):
      * start node exists
      * all declared nodes are reachable from the start node (if required)
      * every edge 'from' is a declared node
      * every non-terminal edge target resolves to a declared node
      * node ids are unique
    """
    problems = []
    declared = declared_ids(graph)

    if not graph['nodes']:
        problems.append('no nodes parsed')
        return problems

    start = start_node(graph)
    if start not in declared:
        problems.append('start node not declared')

    seen = set()
    for n in graph['nodes']:
        if n['id'] in seen:
            problems.append('duplicate node id: %s' % n['id'])
        seen.add(n['id'])

    terminals = terminal_targets(graph)
    for e in graph['edges']:
        if e['from'] not in declared:
            problems.append('edge from undeclared node: %s' % e['from'])
        if e['to'] not in declared and e['to'] not in terminals:
            problems.append('unresolved edge target: %s' % e['to'])

    if require_reachability:
        reach = reachable_ids(graph)
        missing = declared - reach
        if missing:
            problems.append('unreachable nodes: %s' % sorted(missing))

    return problems


def escape_dot_label(s):
    """Escape a string for use inside a Graphviz double-quoted label."""
    if s is None:
        return ''
    s = str(s)
    s = s.replace('\\', '\\\\')
    s = s.replace('"', '\\"')
    return s


def to_dot(graph):
    """Serialize the graph to Graphviz DOT.

    Declared nodes become nodes.  Terminal (undeclared) targets are rendered as
    distinct terminal nodes so the visualization is complete, but they are not
    part of the JSON node list.  Labels are escaped.
    """
    declared = declared_ids(graph)
    terminals = terminal_targets(graph)

    lines = ['digraph dialogue {', '  rankdir=LR;']
    for n in graph['nodes']:
        label = '%s\n[%s]' % (n['id'], n['type'])
        if n['text']:
            label += '\n' + n['text']
        lines.append('  "%s" [label="%s" shape=box];' % (n['id'], escape_dot_label(label)))
    for t in sorted(terminals):
        lines.append('  "%s" [label="%s" shape=point style=filled fillcolor=black];' % (t, escape_dot_label(t)))
    for e in graph['edges']:
        lines.append('  "%s" -> "%s" [label="%s"];' % (e['from'], e['to'], escape_dot_label(e['text'])))
    lines.append('}')
    return '\n'.join(lines) + '\n'


def write_json(graph, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(graph, f, ensure_ascii=False, indent=2)
        f.write('\n')


def write_dot(graph, path):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(to_dot(graph))


def run_parser(input_path, json_path, dot_path):
    """End-to-end entry point: parse, validate, and write JSON + DOT.

    Returns the parsed graph dict.  Raises ValueError if the graph is invalid.
    """
    with open(input_path, 'r', encoding='utf-8') as f:
        text = f.read()
    graph = parse_script(text)
    problems = validate_graph(graph)
    if problems:
        raise ValueError('invalid graph: ' + '; '.join(problems))
    write_json(graph, json_path)
    write_dot(graph, dot_path)
    return graph


def validate_output(json_path, require_reachability=True):
    """Reopen a written JSON deliverable and re-check the invariants.

    Returns a list of problem strings (empty == valid).
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        graph = json.load(f)
    if not isinstance(graph, dict) or 'nodes' not in graph or 'edges' not in graph:
        return ['output is not a {nodes, edges} dict']
    for n in graph['nodes']:
        for k in ('id', 'text', 'speaker', 'type'):
            if k not in n:
                return ['node missing key %s: %s' % (k, n.get('id'))]
    for e in graph['edges']:
        for k in ('from', 'to', 'text'):
            if k not in e:
                return ['edge missing key %s' % k]
    return validate_graph(graph, require_reachability=require_reachability)
