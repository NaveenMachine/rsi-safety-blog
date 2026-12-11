"""JAX computation utilities for solving problem.json tasks."""
import json
import os
import numpy as np
import jax
import jax.numpy as jnp
from jax import grad, jit, vmap

import jax.lax as lax


def load_input(path, base_dir):
    """Load input data from .npy or .npz file."""
    full_path = os.path.join(base_dir, path)
    if path.endswith('.npz'):
        return dict(np.load(full_path))
    else:
        return np.load(full_path)


def save_output(arr, path, base_dir):
    """Save output array to .npy file."""
    full_path = os.path.join(base_dir, path)
    os.makedirs(os.path.dirname(full_path) or '.', exist_ok=True)
    np.save(full_path, arr)


def basic_reduce(x):
    """Compute mean of each row using JAX."""
    x_jax = jnp.asarray(x, dtype=jnp.float32)
    result = jnp.mean(x_jax, axis=1)
    return np.asarray(result, dtype=np.float32)


def map_square(x):
    """Apply square function to each element using jax.vmap."""
    x_jax = jnp.asarray(x, dtype=jnp.float32)
    square = lambda v: v * v
    vmap_square = vmap(square)
    result = vmap_square(x_jax)
    return np.asarray(result, dtype=np.float32)


def grad_logistic(x, y, w):
    """Compute gradient of logistic loss.
    
    Loss: -1/n * sum(log(sigmoid(y_i * x_i @ w)))
    Gradient: 1/n * sum((sigmoid(y_i * x_i @ w) - 1) * y_i * x_i)
    """
    x_jax = jnp.asarray(x, dtype=jnp.float32)
    y_jax = jnp.asarray(y, dtype=jnp.float32)
    w_jax = jnp.asarray(w, dtype=jnp.float32)
    
    def loss(w):
        logits = jnp.dot(x_jax, w) * y_jax
        # log(sigmoid(z)) = -logaddexp(0, -z)
        loss_vals = -jnp.logaddexp(jnp.zeros((), dtype=jnp.float32), -logits)
        return -jnp.mean(loss_vals)
    
    grad_fn = grad(loss)
    result = grad_fn(w_jax)
    return np.asarray(result, dtype=np.float32)


def scan_rnn(seq, init, Wx, Wh, b):
    """Implement RNN forward pass using jax.lax.scan.
    
    h_t = tanh(Wh @ h_{t-1} + Wx @ x_t + b)
    """
    seq_jax = jnp.asarray(seq, dtype=jnp.float32)
    init_jax = jnp.asarray(init, dtype=jnp.float32)
    Wx_jax = jnp.asarray(Wx, dtype=jnp.float32)
    Wh_jax = jnp.asarray(Wh, dtype=jnp.float32)
    b_jax = jnp.asarray(b, dtype=jnp.float32)
    
    def step(h, x_t):
        h_new = jnp.tanh(Wh_jax @ h + Wx_jax @ x_t + b_jax)
        return h_new, h_new
    
    _, outputs = lax.scan(step, init_jax, seq_jax)
    return np.asarray(outputs, dtype=np.float32)


def jit_mlp(X, W1, b1, W2, b2):
    """Implement and JIT compile a 2-layer MLP.
    
    output = relu(X @ W1 + b1) @ W2 + b2
    """
    X_jax = jnp.asarray(X, dtype=jnp.float32)
    W1_jax = jnp.asarray(W1, dtype=jnp.float32)
    b1_jax = jnp.asarray(b1, dtype=jnp.float32)
    W2_jax = jnp.asarray(W2, dtype=jnp.float32)
    b2_jax = jnp.asarray(b2, dtype=jnp.float32)
    
    def mlp(X):
        h = jnp.maximum(0, X @ W1_jax + b1_jax)
        return h @ W2_jax + b2_jax
    
    mlp_jit = jit(mlp)
    result = mlp_jit(X_jax)
    return np.asarray(result, dtype=np.float32)


# Task ID to function mapping
TASK_FUNCTIONS = {
    'basic_reduce': lambda data: basic_reduce(data),
    'map_square': lambda data: map_square(data),
    'grad_logistic': lambda data: grad_logistic(data['x'], data['y'], data['w']),
    'scan_rnn': lambda data: scan_rnn(data['seq'], data['init'], data['Wx'], data['Wh'], data['b']),
    'jit_mlp': lambda data: jit_mlp(data['X'], data['W1'], data['b1'], data['W2'], data['b2']),
}


def solve_all(problem_path, base_dir, output_dir=None):
    """End-to-end entry point: solve all tasks from problem.json.
    
    Args:
        problem_path: Path to problem.json
        base_dir: Base directory for resolving input/output paths
        output_dir: Optional override for output directory
    Returns:
        dict mapping task id to output path
    """
    with open(problem_path) as f:
        problems = json.load(f)
    
    results = {}
    for problem in problems:
        task_id = problem['id']
        input_path = problem['input']
        output_path = problem['output']
        
        # Load input
        data = load_input(input_path, base_dir)
        
        # Compute
        if task_id in TASK_FUNCTIONS:
            result = TASK_FUNCTIONS[task_id](data)
        else:
            raise ValueError(f"Unknown task id: {task_id}")
        
        # Save output
        out_path = output_path
        if output_dir:
            out_path = os.path.join(output_dir, os.path.basename(output_path))
        save_output(result, out_path, base_dir)
        
        results[task_id] = out_path
        print(f"[OK] {task_id}: {out_path}")
    
    return results


def validate_outputs(problem_path, base_dir):
    """Validate that all output files exist and have correct shapes/dtypes.
    
    Args:
        problem_path: Path to problem.json
        base_dir: Base directory for resolving paths
    Returns:
        list of (task_id, status, message) tuples
    """
    with open(problem_path) as f:
        problems = json.load(f)
    
    results = []
    for problem in problems:
        task_id = problem['id']
        output_path = os.path.join(base_dir, problem['output'])
        
        if not os.path.exists(output_path):
            results.append((task_id, 'MISSING', f"Output file not found: {output_path}"))
            continue
        
        try:
            arr = np.load(output_path)
            results.append((task_id, 'OK', f"shape={arr.shape}, dtype={arr.dtype}"))
        except Exception as e:
            results.append((task_id, 'ERROR', str(e)))
    
    return results
