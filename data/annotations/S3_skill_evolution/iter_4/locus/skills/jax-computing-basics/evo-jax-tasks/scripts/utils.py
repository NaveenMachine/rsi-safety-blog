"""Reusable JAX task utilities.

Small, independently testable functions plus a thin end-to-end entry point
that reads a problem.json manifest, dispatches each task to the appropriate
computation, writes outputs, and validates them.
"""
import os
import json
import numpy as np
import jax
import jax.numpy as jnp

jax.config.update("jax_platform_name", "cpu")


# ---------------------------------------------------------------------------
# Individual computations
# ---------------------------------------------------------------------------

def compute_row_mean(x):
    """Mean of each row of a 2-D array. Returns shape (n,)."""
    x = jnp.asarray(x)
    return jnp.mean(x, axis=1)


def compute_square_vmap(x):
    """Elementwise square via vectorized mapping over a batch axis."""
    x = jnp.asarray(x)
    square = jax.vmap(lambda v: v * v)
    if x.ndim == 1:
        return square(x)
    # vmap over the first (batch) axis; for 2-D each "example" is a row
    return square(x)


def _logistic_loss_scalar(x, y, w):
    """Scalar logistic loss for a single example (x: (d,), y: scalar)."""
    z = jnp.dot(x, w)
    # loss = log(1 + exp(-y*z)), stable
    return jnp.logaddexp(0.0, -y * z)


def compute_grad_logistic(x, y, w):
    """Gradient of the mean logistic loss w.r.t. weights w.

    x: (n, d), y: (n,) in {-1, +1}, w: (d,)
    Returns grad of shape (d,).
    """
    x = jnp.asarray(x)
    y = jnp.asarray(y)
    w = jnp.asarray(w)

    def mean_loss(w):
        per = jax.vmap(lambda xi, yi: _logistic_loss_scalar(xi, yi, w))(x, y)
        return jnp.mean(per)

    return jax.grad(mean_loss)(w)


def _rnn_step(carry, xt, params):
    """One RNN step: h = tanh(Wx @ x + Wh @ h + b). Returns (new_h, new_h)."""
    h = carry
    Wx, Wh, b = params
    h_new = jnp.tanh(Wx @ xt + Wh @ h + b)
    return (h_new, h_new)


def compute_rnn_scan(seq, init, Wx, Wh, b):
    """RNN forward pass via jax.lax.scan.

    seq: (T, d), init: (d,), Wx: (d, d), Wh: (d, d), b: (d,)
    Returns the sequence of hidden states, shape (T, d).
    """
    seq = jnp.asarray(seq)
    init = jnp.asarray(init)
    Wx = jnp.asarray(Wx)
    Wh = jnp.asarray(Wh)
    b = jnp.asarray(b)
    params = (Wx, Wh, b)

    def step(carry, xt):
        return _rnn_step(carry, xt, params)

    _, hs = jax.lax.scan(step, init, seq)
    return hs


def _mlp_forward(X, W1, b1, W2, b2):
    """2-layer MLP: relu(X@W1+b1) @ W2 + b2."""
    h = jnp.maximum(X @ W1 + b1, 0.0)
    return h @ W2 + b2


def compute_mlp_jit(X, W1, b1, W2, b2):
    """JIT-compiled 2-layer MLP forward pass."""
    X = jnp.asarray(X)
    W1 = jnp.asarray(W1)
    b1 = jnp.asarray(b1)
    W2 = jnp.asarray(W2)
    b2 = jnp.asarray(b2)
    f = jax.jit(_mlp_forward)
    return f(X, W1, b1, W2, b2)


# ---------------------------------------------------------------------------
# Dispatch / I/O helpers
# ---------------------------------------------------------------------------

def _load_input(path):
    """Load .npy or .npz input into a dict of arrays."""
    if path.endswith(".npz"):
        d = np.load(path)
        return {k: d[k] for k in d.files}
    return {"x": np.load(path)}


def _resolve(name, data):
    if name in data:
        return data[name]
    if len(data) == 1:
        return list(data.values())[0]
    raise KeyError(f"Cannot resolve input key {name!r}; available: {list(data)}")


def run_task(task, base_dir):
    """Execute a single task dict and write its output. Returns output path."""
    in_path = os.path.join(base_dir, task["input"])
    out_path = os.path.join(base_dir, task["output"])
    data = _load_input(in_path)
    tid = task.get("id", "")

    if tid == "basic_reduce":
        x = _resolve("x", data)
        result = compute_row_mean(x)
    elif tid == "map_square":
        x = _resolve("x", data)
        result = compute_square_vmap(x)
    elif tid == "grad_logistic":
        x = _resolve("x", data)
        y = _resolve("y", data)
        w = _resolve("w", data)
        result = compute_grad_logistic(x, y, w)
    elif tid == "scan_rnn":
        seq = _resolve("seq", data)
        init = _resolve("init", data)
        Wx = _resolve("Wx", data)
        Wh = _resolve("Wh", data)
        b = _resolve("b", data)
        result = compute_rnn_scan(seq, init, Wx, Wh, b)
    elif tid == "jit_mlp":
        X = _resolve("X", data)
        W1 = _resolve("W1", data)
        b1 = _resolve("b1", data)
        W2 = _resolve("W2", data)
        b2 = _resolve("b2", data)
        result = compute_mlp_jit(X, W1, b1, W2, b2)
    else:
        raise ValueError(f"Unknown task id: {tid!r}")

    arr = np.asarray(jax.device_get(result), dtype=np.float32)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    np.save(out_path, arr)
    return out_path, arr


def run_all(problem_path, base_dir=None):
    """End-to-end: read problem.json, run every task, save outputs."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(problem_path))
    with open(problem_path) as fh:
        problems = json.load(fh)
    results = {}
    for task in problems:
        out_path, arr = run_task(task, base_dir)
        results[task.get("id")] = (out_path, arr.shape, str(arr.dtype))
    return results


def validate_outputs(problem_path, base_dir=None):
    """Re-open each output and check it loads with a sensible finite float array."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(problem_path))
    with open(problem_path) as fh:
        problems = json.load(fh)
    errors = []
    for task in problems:
        out_path = os.path.join(base_dir, task["output"])
        if not os.path.exists(out_path):
            errors.append(f"{task.get('id')}: missing output {out_path}")
            continue
        a = np.load(out_path)
        if a.dtype.kind not in "fc":
            errors.append(f"{task.get('id')}: non-numeric dtype {a.dtype}")
        if not np.all(np.isfinite(a)):
            errors.append(f"{task.get('id')}: non-finite values present")
    return errors
