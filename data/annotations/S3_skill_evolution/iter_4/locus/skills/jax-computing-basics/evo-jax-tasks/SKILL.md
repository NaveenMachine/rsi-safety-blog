---
name: evo-jax-tasks
description: "Solve a JAX numerical task bundle described by a problem.json manifest. Use when the task requires reading a problem.json with tasks (id/description/input/output), performing JAX computations (row reduction, vmap elementwise ops, gradient of a loss, scan-based RNN forward pass, JIT-compiled MLP) on .npy/.npz inputs, and saving .npy outputs. Provides small testable functions plus an end-to-end runner and validator."
---

# JAX Task Bundle Solver

This skill turns a `problem.json` manifest into a set of `.npy` output files using
JAX. Each task entry has `id`, `description`, `input`, `output`. Inputs are `.npy`
(single array) or `.npz` (named arrays). Outputs are saved as `float32` `.npy`
files at the exact public destination given in the manifest.

## Runtime discovery (do this first)

Never assume shapes or archive keys. Inspect at runtime:

```python
import numpy as np
for k in np.load('data/x.npy').files if False else []: pass
a = np.load('data/x.npy'); print(a.shape, a.dtype)
d = np.load('data/seq.npz'); print({k: d[k].shape for k in d.files})
```

The computation for each task is derived from its `id`/`description` and the
actual input shapes, not from any fixed example.

## Computation semantics (derived from descriptions)

- `basic_reduce` — "mean of each row" → `jnp.mean(x, axis=1)` → shape `(n,)`.
- `map_square` — "square each element using vectorization" → `jax.vmap(lambda v: v*v)` over the batch axis → same shape as input.
- `grad_logistic` — "gradient of logistic loss" → gradient of the mean
  logistic loss `log(1 + exp(-y * x@w))` w.r.t. `w` → shape `(d,)`.
- `scan_rnn` — "RNN forward pass using scan" → `h_t = tanh(Wx@x_t + Wh@h_{t-1} + b)`
  via `jax.lax.scan`, returning the hidden-state sequence → shape `(T, d)`.
- `jit_mlp` — "2-layer MLP, JIT compiled" → `relu(X@W1+b1) @ W2 + b2` wrapped
  in `jax.jit` → shape `(n, out)`.

## End-to-end usage (runnable as written)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-tasks/scripts')
from utils import run_all, validate_outputs

results = run_all('/app/problem.json')
for k, v in results.items():
    print(k, v)
errors = validate_outputs('/app/problem.json')
print('validation errors:', errors)
assert not errors, errors
```

`run_all(problem_path, base_dir=None)` resolves `input`/`output` paths relative
to the manifest's directory (or an explicit `base_dir`), dispatches each task by
`id`, materializes JAX device arrays with `jax.device_get`, casts to `float32`,
and saves with `np.save`. `validate_outputs` reopens every output and fails
closed if a file is missing, non-numeric, or contains non-finite values.

## Individual functions (unit-testable)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-tasks/scripts')
from utils import (compute_row_mean, compute_square_vmap, compute_grad_logistic,
                   compute_rnn_scan, compute_mlp_jit)
```

Each takes plain arrays (numpy or jax) and returns a JAX array. Compare small
cases against an untransformed NumPy formulation when validating.

## Verification checklist

- Output shape matches the reduction/mapping semantics of the description.
- dtype is `float32` (standard array format, NumPy-loadable).
- All values finite.
- Device arrays materialized before process exit (`jax.device_get`).
- `validate_outputs` returns no errors.
