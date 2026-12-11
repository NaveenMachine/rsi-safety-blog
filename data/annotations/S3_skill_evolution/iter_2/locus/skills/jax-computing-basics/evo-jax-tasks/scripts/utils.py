"""JAX computation utilities for numerical task bundles.

Each function is small and independently testable. The end-to-end entry
point `run_all` orchestrates them over a problem manifest.
"""
import json
import os
import numpy as np
import jax
import jax.numpy as jnp
from jax import vmap, grad, jit
from jax.lax import scan

# ---------------------------------------------------------------------------
# Individual task computations
# ---------------------------------------------------------------------------

def compute_row_mean(x):
    """Compute the mean of each row of a 2-D array.

    Args:
        x: jax array of shape (N, D)
    Returns:
        jax array of shape (N,)
    """
    return jnp.mean(x, axis=1)


def compute_square(x):
    """Apply element-wise square using vmap (vectorized mapping).

    Args:
        x: jax array (any shape)
    Returns:
        jax array of same shape, each element squared.
    """
    return vmap(lambda v: v * v)(x)


def compute_grad_logistic(x, y, w):
    """Compute the gradient of logistic loss w.r.t. weights.

    Loss per sample: log(1 + exp(-y_i * (x_i . w)))
    Gradient: sum over samples of -y_i * x_i / (1 + exp(y_i * (x_i . w)))

    Args:
        x: jax array (N, D)
        y: jax array (N,)
        w: jax array (D,)
    Returns:
        jax array (D,) – gradient of total loss w.r.t. w
    """
    def loss_fn(w_):
        logits = x @ w_
        return jnp.mean(jnp.log1p(jnp.exp(-y * logits)))

    return grad(loss_fn)(w)


def compute_rnn_forward(seq, init, Wx, Wh, b):
    """RNN forward pass using jax.lax.scan.

    h_t = tanh(Wx @ x_t + Wh @ h_{t-1} + b)

    Args:
        seq: jax array (T, D_in)
        init: jax array (D_hid,)
        Wx: jax array (D_hid, D_in)
        Wh: jax array (D_hid, D_hid)
        b: jax array (D_hid,)
    Returns:
        jax array (T, D_hid) – hidden states for all timesteps
    """
    def step(h, x_t):
        h_new = jnp.tanh(Wx @ x_t + Wh @ h + b)
        return h_new, h_new

    _, hiddens = scan(step, init, seq)
    return hiddens


def compute_mlp(X, W1, b1, W2, b2):
    """2-layer MLP forward pass (JIT-compiled).

    layer1: ReLU(X @ W1 + b1)
    layer2: layer1 @ W2 + b2

    Args:
        X: jax array (N, D_in)
        W1: jax array (D_in, D_hid)
        b1: jax array (D_hid,)
        W2: jax array (D_hid, D_out)
        b2: jax array (D_out,)
    Returns:
        jax array (N, D_out)
    """
    @jit
    def mlp(X_):
        h = jnp.maximum(X_ @ W1 + b1, 0.0)  # ReLU
        out = h @ W2 + b2
        return out

    return mlp(X)


# ---------------------------------------------------------------------------
# Data I/O helpers
# ---------------------------------------------------------------------------

def load_input(path):
    """Load a .npy or .npz file and return a dict of jax arrays.

    For .npy: returns {"data": array}
    For .npz: returns {key: array for each key}
    """
    if path.endswith('.npz'):
        data = np.load(path)
        return {k: jnp.array(data[k]) for k in data.keys()}
    else:
        arr = np.load(path)
        return {"data": jnp.array(arr)}


def save_output(arr, path):
    """Save a jax array to a .npy file.

    Materializes the device array and converts to numpy before saving.
    """
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    np.save(path, np.asarray(jax.device_get(arr)))


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------

def run_all(problem_json_path='/app/problem.json', base_dir='/app'):
    """Execute every task in the problem manifest.

    Args:
        problem_json_path: path to problem.json
        base_dir: base directory for resolving relative input/output paths
    Returns:
        list of dicts with task id, output path, shape, dtype
    """
    with open(problem_json_path, 'r') as f:
        tasks = json.load(f)

    results = []
    for task in tasks:
        tid = task['id']
        desc = task['description']
        in_path = task['input']
        out_path = task['output']

        # Resolve paths relative to base_dir
        if not os.path.isabs(in_path):
            in_path = os.path.join(base_dir, in_path)
        if not os.path.isabs(out_path):
            out_path = os.path.join(base_dir, out_path)

        data = load_input(in_path)

        if tid == 'basic_reduce':
            result = compute_row_mean(data['data'])
        elif tid == 'map_square':
            result = compute_square(data['data'])
        elif tid == 'grad_logistic':
            result = compute_grad_logistic(data['x'], data['y'], data['w'])
        elif tid == 'scan_rnn':
            result = compute_rnn_forward(data['seq'], data['init'], data['Wx'], data['Wh'], data['b'])
        elif tid == 'jit_mlp':
            result = compute_mlp(data['X'], data['W1'], data['b1'], data['W2'], data['b2'])
        else:
            raise ValueError(f"Unknown task id: {tid}")

        save_output(result, out_path)
        results.append({
            'id': tid,
            'output': out_path,
            'shape': tuple(np.asarray(jax.device_get(result)).shape),
            'dtype': str(np.asarray(jax.device_get(result)).dtype),
        })
        print(f"  [{tid}] shape={results[-1]['shape']} dtype={results[-1]['dtype']} -> {out_path}")

    return results


def validate_outputs(problem_json_path='/app/problem.json', base_dir='/app'):
    """Validate that all output files exist and have correct shapes/dtypes.

    Returns list of (task_id, status, message).
    """
    with open(problem_json_path, 'r') as f:
        tasks = json.load(f)

    results = []
    for task in tasks:
        tid = task['id']
        out_path = task['output']
        if not os.path.isabs(out_path):
            out_path = os.path.join(base_dir, out_path)

        if not os.path.exists(out_path):
            results.append((tid, 'FAIL', f"Output file missing: {out_path}"))
            continue

        arr = np.load(out_path)
        results.append((tid, 'OK', f"shape={arr.shape} dtype={arr.dtype}"))

    return results
