"""Reusable helpers for the Three.js -> OBJ (Z-up) export skill.

Each function is small and independently testable. The end-to-end entry point
is `run_export` which orchestrates the Node exporter, and `validate_obj` which
reopens the deliverable and checks instruction-level invariants.
"""
import json
import os
import re
import subprocess
import sys

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORTER = os.path.join(SKILL_DIR, 'scripts', 'export_obj.mjs')


def run_node(script, *args, cwd=None, node_modules=None):
    """Run a node script and return (returncode, stdout, stderr).

    node_modules: optional path to a directory containing node_modules so that
    bare package imports (e.g. 'three') resolve even when the script lives
    outside the project. Passed via NODE_PATH.
    """
    import os as _os
    env = dict(_os.environ)
    if node_modules:
        env['NODE_PATH'] = node_modules
    proc = subprocess.run(
        ['node', script, *args],
        capture_output=True, text=True, cwd=cwd, env=env
    )
    return proc.returncode, proc.stdout, proc.stderr


def parse_obj(path):
    """Parse an OBJ file into structured records.

    Returns dict with 'objects' (list of {name, vertices, normals, uvs, faces}),
    'vertices' (flat list of [x,y,z] in file order), 'normals', 'uvs'.
    """
    objects = []
    cur = None
    vertices, normals, uvs = [], [], []
    with open(path) as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split()
            tag = parts[0]
            if tag == 'o':
                cur = {'name': parts[1], 'vertices': [], 'normals': [], 'uvs': [], 'faces': []}
                objects.append(cur)
            elif tag == 'v':
                v = [float(parts[1]), float(parts[2]), float(parts[3])]
                vertices.append(v)
                if cur is not None:
                    cur['vertices'].append(v)
            elif tag == 'vn':
                n = [float(parts[1]), float(parts[2]), float(parts[3])]
                normals.append(n)
                if cur is not None:
                    cur['normals'].append(n)
            elif tag == 'vt':
                t = [float(parts[1]), float(parts[2])]
                uvs.append(t)
                if cur is not None:
                    cur['uvs'].append(t)
            elif tag == 'f':
                if cur is None:
                    cur = {'name': 'default', 'vertices': [], 'normals': [], 'uvs': [], 'faces': []}
                    objects.append(cur)
                cur['faces'].append(parts[1:])
    return {'objects': objects, 'vertices': vertices, 'normals': normals, 'uvs': uvs}


def validate_obj(obj_path, expected_objects=None, tol=1e-6):
    """Validate the exported OBJ against instruction-level invariants.

    Checks:
      - file exists and is non-empty
      - has at least one 'o' object, vertices, and faces
      - all face indices are 1-based and in range for their object's vertex count
        (using the global cumulative offset semantics of OBJ)
      - every vertex is finite
      - Z-up sanity: the object's vertical axis (was +Y in three.js) now maps to +Z,
        i.e. the max of the z-extent should be positive and comparable to the old y-extent.
    Returns (ok: bool, report: str).
    """
    report = []
    ok = True
    if not os.path.exists(obj_path) or os.path.getsize(obj_path) == 0:
        return False, 'OBJ file missing or empty: ' + obj_path
    data = parse_obj(obj_path)
    n_v = len(data['vertices'])
    n_f = sum(len(o['faces']) for o in data['objects'])
    n_o = len(data['objects'])
    report.append('objects=%d vertices=%d faces=%d' % (n_o, n_v, n_f))
    if n_o == 0:
        ok = False; report.append('FAIL: no objects')
    if n_v == 0:
        ok = False; report.append('FAIL: no vertices')
    if n_f == 0:
        ok = False; report.append('FAIL: no faces')
    # finite check
    for i, v in enumerate(data['vertices']):
        if any(not (x == x and abs(x) != float('inf')) for x in v):
            ok = False; report.append('FAIL: non-finite vertex %d' % i); break
    # index range check: OBJ face indices are 1-based and GLOBAL across the whole
    # file (cumulative over all objects). Any index must be in 1..n_v where n_v is
    # the total vertex count in the file.
    for o in data['objects']:
        for face in o['faces']:
            for tok in face:
                vidx = int(tok.split('/')[0])
                if vidx < 1 or vidx > n_v:
                    ok = False
                    report.append('FAIL: out-of-range index %d in %s (total vertices %d)' % (vidx, o['name'], n_v))
                    if sum(1 for r in report if r.startswith('FAIL: out-of-range')) > 20:
                        report.append('... (further out-of-range failures omitted)')
                        return ok, '\n'.join(report)
    # Z-up sanity: extent along Z should be positive and the top of the model above origin
    if n_v:
        zs = [v[2] for v in data['vertices']]
        ys = [v[1] for v in data['vertices']]
        zs_max = max(zs)
        report.append('z-extent=[%.3f, %.3f] y-extent=[%.3f, %.3f]' % (min(zs), zs_max, min(ys), max(ys)))
        if zs_max <= 0:
            ok = False; report.append('FAIL: no vertices above Z=0 (expected Z-up model)')
    if expected_objects is not None:
        names = [o['name'].rsplit('_inst', 1)[0] for o in data['objects']]
        for exp in expected_objects:
            if not any(exp in n for n in names):
                ok = False; report.append('FAIL: expected object %r not found (have %s)' % (exp, names))
    return ok, '\n'.join(report)


def run_export(input_js, output_obj, expected_objects=None):
    """End-to-end: run the Node exporter on input_js -> output_obj, then validate.

    Returns (ok: bool, report: str).
    """
    # Resolve the project dir (where node_modules lives) from the input file.
    in_dir = os.path.dirname(os.path.abspath(input_js))
    proj_dir = in_dir
    for _ in range(5):
        if os.path.isdir(os.path.join(proj_dir, 'node_modules')):
            break
        parent = os.path.dirname(proj_dir)
        if parent == proj_dir:
            break
        proj_dir = parent
    nm = os.path.join(proj_dir, 'node_modules') if os.path.isdir(os.path.join(proj_dir, 'node_modules')) else None
    rc, out, err = run_node(EXPORTER, input_js, output_obj, cwd=proj_dir, node_modules=nm)
    if rc != 0:
        return False, 'exporter failed rc=%d\n%s\n%s' % (rc, out, err)
    ok, report = validate_obj(output_obj, expected_objects=expected_objects)
    return ok, report + '\n' + out


if __name__ == '__main__':
    # CLI: utils.py <input.js> <output.obj> [expected_name ...]
    args = sys.argv[1:]
    if len(args) < 2:
        print('Usage: utils.py <input.js> <output.obj> [expected_name ...]')
        sys.exit(2)
    inp, outp = args[0], args[1]
    exp = args[2:] or None
    ok, report = run_export(inp, outp, expected_objects=exp)
    print(report)
    print('VALID' if ok else 'INVALID')
    sys.exit(0 if ok else 1)
