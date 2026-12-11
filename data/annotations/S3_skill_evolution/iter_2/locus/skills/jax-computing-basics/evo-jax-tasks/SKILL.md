---
name: evo-jax-tasks
description: "Solve JAX numerical computation tasks from a problem.json manifest. Use when the task requires reading a problem.json file with JAX tasks (reductions, vmap, grad, scan, jit) and producing .npy output files. Covers row means, element-wise ops, logistic loss gradients, RNN forward passes, and MLP forward passes."
---

# JAX Numerical Task Solver

Solves a set of JAX programming tasks defined in a `problem.json` manifest. Each task specifies an input data file (`.npy` or `.npz`), a computation description, and an output file path.

## Quick Start (end-to-end)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-tasks/scripts')
from utils import run_all, validate_outputs

# Run all tasks from the manifest
results = run_all(problem_json_path='/app/problem.json', base_dir='/app')
for r in results:
    print(r)

# Validate outputs
for tid, status, msg in validate_outputs('/app/problem.json', '/app'):
    print(f"{tid}: {status} {msg}")
```

## Task Computations

| Task ID | Description | JAX Feature | Input Keys | Output Shape |
|---|---|---|---|---|
| basic_reduce | Mean of each row | jnp.mean | data (N,D) | (N,) |
| map_square | Element-wise square | vmap | data (N,D) | (N,D) |
| grad_logistic | Gradient of logistic loss | grad | x(N,D), y(N,), w(D,) | (D,) |
| scan_rnn | RNN forward pass | scan | seq(T,D), init(H), Wx(H,D), Wh(H,H), b(H) | (T,H) |
| jit_mlp | 2-layer MLP forward | jit | X(N,D), W1(D,H), b1(H), W2(H,O), b2(O) | (N,O) |

## Key Implementation Details

- **Logistic loss**: `log(1 + exp(-y_i * (x_i . w)))`. Gradient is `sum_i -y_i * x_i / (1 + exp(y_i * (x_i . w)))`. Use `jnp.log1p(jnp.exp(...))` for numerical stability.
- **RNN**: `h_t = tanh(Wx @ x_t + Wh @ h_{t-1} + b)`. Use `jax.lax.scan` with carry=hidden state, output=hidden state.
- **MLP**: `ReLU(X @ W1 + b1) @ W2 + b2`. Wrap in `jax.jit` for compilation.
- **vmap**: Lift a scalar square function `lambda v: v*v` over the array.

## Data I/O

- `.npy` files: single array, loaded as `{"data": array}`
- `.npz` files: named arrays, loaded as `{key: array}`
- All arrays converted to `jnp.array` on load
- Output saved via `np.save` after `jax.device_get` materialization

## Scripts

- `scripts/utils.py` – all computation functions, I/O helpers, and the `run_all` / `validate_outputs` entry points

## Validation

After running, call `validate_outputs` to confirm every output file exists with a valid shape and dtype. For numerical correctness, compare small calculations against untransformed NumPy formulations when practical.
