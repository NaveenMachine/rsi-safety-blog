"""Reusable JAX computation tasks driven by a problem.json manifest.

Each function is small and independently testable. The end-to-end entry
point (run_all) discovers the current problem manifest at runtime and
orchestrates the per-task helpers; validate_outputs reopens the produced
artifacts and checks instruction-level invariants.
"""
import json
import os

import numpy as np
import jax
import jax.numpy as jnp
from jax import grad, jit, vmap


def _np_to_jnp(a):
    return jnp.asarray(a)


def _to_numpy(a):
    return np.asarray(jax.device_get(a))


def basic_reduce(x):
    """Compute the mean of each row of x (reduce over axis=1)."""
    xj = _np_to_jnp(x)
    return _to_numpy(jnp.mean(xj, axis=1))


def map_square(x):
    """Apply the square function to each element using vectorization (vmap)."""
    xj = _np_to_jnp(x)
    sq = vmap(lambda t: t * t)
    return _to_numpy(sq(xj))


def grad_logistic(x, y, w):
    """Gradient of the (mean) logistic loss wrt w.

    logistic loss per example: log(1 + exp(-y_i * (x_i . w))), y in {-1, +1}.
    dL/dw = -mean_i( y_i * x_i * sigmoid(-y_i * (x_i . w)) )
    """
    xj = _np_to_jnp(x)
    yj = _np_to_jnp(y)

    def loss(w):
        logits = jnp.dot(xj, w) * yj
        # numerically stable log(1+exp(-z))
        return jnp.mean(jnp.logaddexp(0.0, -logits))

    g = grad(loss)(_np_to_jnp(w))
    return _to_numpy(g)


def scan_rnn(seq, init, Wx, Wh, b):
    """RNN forward pass using jax.lax.scan.

    h_t = tanh(Wh @ h_{t-1} + Wx @ x_t + b); carry the hidden state and
    collect the per-timestep hidden states as the output, shape (T, hidden).
    """
    from jax import lax
    seqj = _np_to_jnp(seq)
    initj = _np_to_jnp(init)
    Wxj = _np_to_jnp(Wx)
    Whj = _np_to_jnp(Wh)
    bj = _np_to_jnp(b)

    def step(h, x):
        h_next = jnp.tanh(Whj @ h + Wxj @ x + bj)
        return h_next, h_next

    _, hs = lax.scan(step, initj, seqj)
    # hs has shape (T, hidden): the hidden state produced at each timestep
    return _to_numpy(hs)


def jit_mlp(X, W1, b1, W2, b2):
    """2-layer MLP forward pass, JIT compiled.

    h = relu(X @ W1 + b1); out = h @ W2 + b2
    """
    Xj = _np_to_jnp(X)
    W1j = _np_to_jnp(W1)
    b1j = _np_to_jnp(b1)
    W2j = _np_to_jnp(W2)
    b2j = _np_to_jnp(b2)

    @jit
    def mlp(X_):
        h = jnp.maximum(0.0, X_ @ W1j + b1j)
        return h @ W2j + b2j

    return _to_numpy(mlp(Xj))


def _load_input(path):
    """Load a .npy (single array) or .npz (dict of arrays) file."""
    if path.endswith(".npz"):
        return dict(np.load(path))
    return np.load(path)


_TASK_FUNCS = {
    "basic_reduce": lambda d: basic_reduce(d),
    "map_square": lambda d: map_square(d),
    "grad_logistic": lambda d: grad_logistic(d["x"], d["y"], d["w"]),
    "scan_rnn": lambda d: scan_rnn(d["seq"], d["init"], d["Wx"], d["Wh"], d["b"]),
    "jit_mlp": lambda d: jit_mlp(d["X"], d["W1"], d["b1"], d["W2"], d["b2"]),
}


def run_all(problem_path, base_dir, out_dir=None):
    """End-to-end: read problem.json, compute every task, save outputs.

    Paths in the manifest are resolved relative to base_dir. If out_dir is
    given, outputs are written there; otherwise next to base_dir.
    Returns a list of (id, output_path) tuples.
    """
    with open(problem_path) as f:
        problems = json.load(f)
    if out_dir is None:
        out_dir = base_dir
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for p in problems:
        pid = p["id"]
        data = _load_input(os.path.join(base_dir, p["input"]))
        func = _TASK_FUNCS.get(pid)
        if func is None:
            raise ValueError("No implementation for task id: %s" % pid)
        out = func(data)
        out_path = os.path.join(out_dir, os.path.basename(p["output"]))
        np.save(out_path, out)
        results.append((pid, out_path))
    return results


def validate_outputs(problem_path, base_dir, out_dir=None):
    """Reopen produced outputs and check instruction-level invariants.

    Checks: file exists, finite values, and per-task shape/dtype expectations.
    """
    with open(problem_path) as f:
        problems = json.load(f)
    if out_dir is None:
        out_dir = base_dir
    errors = []
    for p in problems:
        pid = p["id"]
        out_path = os.path.join(out_dir, os.path.basename(p["output"]))
        if not os.path.exists(out_path):
            errors.append("%s: missing output %s" % (pid, out_path))
            continue
        out = np.load(out_path)
        if not np.all(np.isfinite(out)):
            errors.append("%s: non-finite values" % pid)
        data = _load_input(os.path.join(base_dir, p["input"]))
        if pid == "basic_reduce":
            if out.shape != (data.shape[0],):
                errors.append("basic_reduce: shape %s != %s" % (out.shape, (data.shape[0],)))
        elif pid == "map_square":
            if out.shape != data.shape:
                errors.append("map_square: shape mismatch")
        elif pid == "grad_logistic":
            if out.shape != data["w"].shape:
                errors.append("grad_logistic: shape %s != %s" % (out.shape, data["w"].shape))
        elif pid == "scan_rnn":
            if out.shape != (data["seq"].shape[0], data["init"].shape[0]):
                errors.append("scan_rnn: shape %s != %s" % (out.shape, (data["seq"].shape[0], data["init"].shape[0])))
        elif pid == "jit_mlp":
            if out.shape != (data["X"].shape[0], data["W2"].shape[1]):
                errors.append("jit_mlp: shape %s != %s" % (out.shape, (data["X"].shape[0], data["W2"].shape[1])))
    return errors
