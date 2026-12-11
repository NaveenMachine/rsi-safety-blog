---
name: evo-jax-tasks
description: "Solve JAX numerical task bundles defined by a problem.json manifest. Use when the task provides a problem.json with id/description/input/output fields and requires JAX computations (row reduce, vmap elementwise, grad of logistic loss, scan RNN, JIT 2-layer MLP) whose results must be saved as .npy files. Discovers data shapes/keys at runtime, writes each output, and validates against independent reference recomputations."
---

# JAX Task Bundle Solver

Solves a manifest of JAX computation tasks. Each task in `problem.json` has
`id`, `description`, `input` (relative path to `.npy`/`.npz`), and `output`
(relative path to write the result). All shapes, dtypes, and archive keys are
discovered at runtime — never assumed.

## Computation semantics (derived from task descriptions)

- `basic_reduce`: mean of each row → `jnp.mean(x, axis=-1)`, shape `(N,)`.
- `map_square`: square every element via vectorization → `jax.vmap(lambda t: t*t)(x)`.
- `grad_logistic`: gradient of mean logistic loss `mean_i log(1+exp(-y_i·(w·x_i)))`
  w.r.t. `w` → `jax.grad(loss)(w)`, shape `(D,)`. Reference: `-x.T @ (sig-1)/n`.
- `scan_rnn`: RNN forward pass `h_{t+1}=tanh(Wx@x_t + Wh@h_t + b)` from `init`
  via `jax.lax.scan` → returns hidden-state sequence, shape `(T,H)`.
- `jit_mlp`: 2-layer MLP `h=relu(X@W1+b1); out=h@W2+b2`, JIT-compiled with
  `jax.jit` → shape equals `(batch, out_dim)`.

## End-to-end workflow

The FIRST block is a complete, runnable fresh-agent example. It calls the
end-to-end entry point and then the validator. Only the manifest and base
directory paths are caller arguments; all computation and dispatch happen
inside the skill.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-jax-tasks/scripts')
from utils import run_all, validate_outputs

results = run_all(problem_path='/app/problem.json', base_dir='/app')
for task_id, out_path, shape in results:
    print(task_id, '->', out_path, shape)

errors = validate_outputs(problem_path='/app/problem.json', base_dir='/app')
print('validation errors:', errors)
assert not errors, errors
print('ALL TASKS PASSED')
```

## Utility functions (scripts/utils.py)

- `basic_reduce(x)` → per-row mean.
- `map_square(x)` → elementwise square via `vmap`.
- `grad_logistic(x, y, w)` → gradient of mean logistic loss w.r.t. `w`.
- `scan_rnn(seq, init, Wx, Wh, b)` → RNN hidden-state sequence via `lax.scan`.
- `mlp_forward(X, W1, b1, W2, b2, relu=True)` → 2-layer MLP forward pass.
- `jit_mlp(X, W1, b1, W2, b2, relu=True)` → JIT-compiled MLP forward pass.
- `run_all(problem_path, base_dir)` → dispatch every task, save each output.
- `validate_outputs(problem_path, base_dir)` → reopen outputs, check finiteness,
  shape, and value agreement with an independent reference recomputation.

## Correctness notes

- Always materialize JAX device arrays with `np.asarray(jax.device_get(a))`
  before saving/exiting so results are concrete numpy arrays.
- `jax.grad` requires a scalar-valued loss; use the mean (reduction) so the
  gradient is a vector of the same shape as `w`.
- For `scan_rnn`, the carry is the hidden state and the per-step output is the
  new hidden state; `lax.scan` returns `(final_carry, stacked_outputs)`.
- Validate by comparing against an *untransformed* NumPy formulation (e.g. a
  Python loop for the RNN, closed form for the logistic gradient) to catch
  axis/operand/recurrence mistakes.
