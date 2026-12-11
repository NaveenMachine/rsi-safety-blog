---
name: evo-jax-computing
description: "Solve JAX numerical computation tasks defined in problem.json. Use when given a problem.json with tasks that require JAX operations (reduce, vmap, grad, scan, jit) on .npy/.npz input data to produce .npy output files."
---

# JAX Computing Skill

Solves numerical computation tasks defined in a `problem.json` manifest. Each task specifies an input data file (`.npy` or `.npz`), a computation description, and an output file path. All computations use JAX with appropriate transformations.

## Supported Task Types

| Task ID | Description | JAX Transform |
|---------|-------------|---------------|
| basic_reduce | Mean of each row | `jnp.mean(x, axis=1)` |
| map_square | Square each element | `jax.vmap(lambda v: v*v)` |
| grad_logistic | Gradient of logistic loss | `jax.grad` |
| scan_rnn | RNN forward pass | `jax.lax.scan` |
| jit_mlp | 2-layer MLP forward | `jax.jit` |

## Computation Details

### basic_reduce
```
result = jnp.mean(x, axis=1)  # shape: (n,)
```

### map_square
```
result = vmap(lambda v: v * v)(x)  # shape: (n, m)
```

### grad_logistic
Loss function: `-1/n * sum(log(sigmoid(y_i * x_i @ w)))`
where y is in {-1, 1}. The gradient is computed via `jax.grad`:
```
def loss(w):
    logits = jnp.dot(x, w) * y
    loss_vals = -jnp.logaddexp(jnp.zeros(()), -logits)
    return -jnp.mean(loss_vals)
result = grad(loss)(w)  # shape: (d,)
```

### scan_rnn
RNN step: `h_t = tanh(Wh @ h_{t-1} + Wx @ x_t + b)`
```
def step(h, x_t):
    h_new = jnp.tanh(Wh @ h + Wx @ x_t + b)
    return h_new, h_new
_, outputs = lax.scan(step, init, seq)  # shape: (T, d)
```

### jit_mlp
2-layer MLP: `relu(X @ W1 + b1) @ W2 + b2`
```
def mlp(X):
    h = jnp.maximum(0, X @ W1 + b1)
    return h @ W2 + b2
result = jit(mlp)(X)  # shape: (n, out_dim)
```

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-computing/scripts')
from utils import solve_all, validate_outputs

# Solve all tasks
results = solve_all('/app/problem.json', '/app')

# Validate outputs
for task_id, status, msg in validate_outputs('/app/problem.json', '/app'):
    print(f"{task_id}: {status} - {msg}")
```

## Individual Functions

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-computing/scripts')
from utils import basic_reduce, map_square, grad_logistic, scan_rnn, jit_mlp

# Example: basic_reduce
import numpy as np
x = np.load('/app/data/x.npy')
result = basic_reduce(x)
np.save('/app/basic_reduce.npy', result)
```

## Key Implementation Notes

- All arrays are cast to `float32` to match input dtypes
- `jax.grad` expects a scalar-valued function; the loss returns a scalar mean
- `jax.lax.scan` returns `(final_carry, stacked_outputs)`; use the outputs
- `jax.jit` wraps the MLP for compilation; the function is traced and compiled
- Output files are saved as `.npy` using `np.save`
- Use `jnp.logaddexp` for numerically stable `log(sigmoid(z))` computation
