"""Reusable JAX computation utilities for the problem.json task bundle.

Each function is small and independently testable. The end-to-end entry point
(run_all) discovers the task manifest and data at runtime and writes every
output file. validate_outputs reopens the deliverables and checks invariants.
"""
import json
import os

import jax
import jax.numpy as jnp
import numpy as np


def to_jax(arr):
    """Convert a numpy array to a JAX array (float32 preserved)."""
    return jnp.asarray(arr)


def to_numpy(jarr):
    """Materialize a JAX device array into a numpy array before exit."""
    return np.asarray(jax.device_get(jarr))


# ---------------------------------------------------------------------------
# Task computations (each takes raw numpy inputs, returns numpy output)
# ---------------------------------------------------------------------------

def basic_reduce(x):
    """Compute the mean of each row of x (reduce over the last axis)."""
    out = jnp.mean(to_jax(x), axis=-1)
    return to_numpy(out)


def map_square(x):
    """Apply the square function to each element using vectorization (vmap)."""
    square = jax.vmap(lambda t: t * t)
    out = square(to_jax(x))
    return to_numpy(out)


def grad_logistic(x, y, w):
    """Compute the gradient of the (mean) logistic loss with respect to w.

    loss(w) = mean_i [ log(1 + exp(-y_i * (w . x_i))) ]
    gradient = d/dw loss, a vector of shape (D,).
    """
    xj = to_jax(x)
    yj = to_jax(y)
    wj = to_jax(w)

    def loss(w):
        logits = xj @ w
        return jnp.mean(jnp.logaddexp(0.0, -yj * logits))

    g = jax.grad(loss)(wj)
    return to_numpy(g)


def scan_rnn(seq, init, Wx, Wh, b):
    """RNN forward pass using jax.lax.scan.

    h_{t+1} = tanh(Wx @ x_t + Wh @ h_t + b), starting from h_0 = init.
    Returns the sequence of hidden states with shape (T, H).
    """
    seqj = to_jax(seq)
    initj = to_jax(init)
    Wxj = to_jax(Wx)
    Whj = to_jax(Wh)
    bj = to_jax(b)

    def step(h, x_t):
        h_next = jnp.tanh(Wxj @ x_t + Whj @ h + bj)
        return h_next, h_next

    _, hs = jax.lax.scan(step, initj, seqj)
    return to_numpy(hs)


def _relu(z):
    return jnp.maximum(0.0, z)


def mlp_forward(X, W1, b1, W2, b2, relu=True):
    """Forward pass of a 2-layer MLP: h = act(X W1 + b1); out = h W2 + b2."""
    Xj = to_jax(X)
    h = Xj @ to_jax(W1) + to_jax(b1)
    if relu:
        h = _relu(h)
    out = h @ to_jax(W2) + to_jax(b2)
    return out


def jit_mlp(X, W1, b1, W2, b2, relu=True):
    """Implement and JIT-compile a 2-layer MLP, returning its output."""
    compiled = jax.jit(lambda X, W1, b1, W2, b2: mlp_forward(X, W1, b1, W2, b2, relu=relu))
    out = compiled(to_jax(X), to_jax(W1), to_jax(b1), to_jax(W2), to_jax(b2))
    return to_numpy(out)


# ---------------------------------------------------------------------------
# Task dispatch / end-to-end entry point
# ---------------------------------------------------------------------------

_TASKS = {
    "basic_reduce": lambda d: basic_reduce(d["x"]),
    "map_square": lambda d: map_square(d["x"]),
    "grad_logistic": lambda d: grad_logistic(d["x"], d["y"], d["w"]),
    "scan_rnn": lambda d: scan_rnn(d["seq"], d["init"], d["Wx"], d["Wh"], d["b"]),
    "jit_mlp": lambda d: jit_mlp(d["X"], d["W1"], d["b1"], d["W2"], d["b2"]),
}


def _load_input(path):
    """Load a .npy or .npz input relative to base_dir into a dict of arrays."""
    if path.endswith(".npz"):
        return {k: np.asarray(v) for k, v in np.load(path).items()}
    return {"x": np.load(path)}


def run_all(problem_path="/app/problem.json", base_dir="/app"):
    """Execute every task in the manifest and write its output file.

    Returns a list of (task_id, output_path, output_shape) tuples.
    """
    with open(problem_path) as f:
        problems = json.load(f)
    results = []
    for p in problems:
        task_id = p["id"]
        in_path = os.path.join(base_dir, p["input"])
        out_path = os.path.join(base_dir, p["output"])
        data = _load_input(in_path)
        out = _TASKS[task_id](data)
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        np.save(out_path, out)
        results.append((task_id, out_path, out.shape))
    return results


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_outputs(problem_path="/app/problem.json", base_dir="/app", rtol=1e-5, atol=1e-5):
    """Reopen every output and check it is finite, has the expected shape, and
    matches an independent (untransformed / reference) recomputation."""
    with open(problem_path) as f:
        problems = json.load(f)
    errors = []
    for p in problems:
        task_id = p["id"]
        out_path = os.path.join(base_dir, p["output"])
        if not os.path.exists(out_path):
            errors.append(f"{task_id}: missing output {out_path}")
            continue
        saved = np.load(out_path)
        if not np.all(np.isfinite(saved)):
            errors.append(f"{task_id}: non-finite values in output")
        # independent reference recomputation
        data = _load_input(os.path.join(base_dir, p["input"]))
        if task_id == "basic_reduce":
            ref = np.mean(data["x"], axis=-1)
        elif task_id == "map_square":
            ref = data["x"] ** 2
        elif task_id == "grad_logistic":
            x, y, w = data["x"], data["y"], data["w"]
            logits = x @ w
            sig = 1.0 / (1.0 + np.exp(y * logits))  # sigmoid(-y*logits)
            ref = -x.T @ (y * sig) / len(y)
        elif task_id == "scan_rnn":
            seq, init, Wx, Wh, b = data["seq"], data["init"], data["Wx"], data["Wh"], data["b"]
            h = init.copy()
            hs = []
            for t in range(len(seq)):
                h = np.tanh(Wx @ seq[t] + Wh @ h + b)
                hs.append(h)
            ref = np.stack(hs)
        elif task_id == "jit_mlp":
            X, W1, b1, W2, b2 = data["X"], data["W1"], data["b1"], data["W2"], data["b2"]
            h = np.maximum(0.0, X @ W1 + b1)
            ref = h @ W2 + b2
        else:
            errors.append(f"{task_id}: unknown task, cannot validate")
            continue
        if ref.shape != saved.shape:
            errors.append(f"{task_id}: shape mismatch saved={saved.shape} ref={ref.shape}")
        elif not np.allclose(saved, ref, rtol=rtol, atol=atol):
            errors.append(f"{task_id}: values differ from reference (max diff={np.max(np.abs(saved - ref))})")
    return errors
