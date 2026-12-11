---
name: evo-jax-tasks
description: "Solve a JAX numerical task bundle driven by a problem.json manifest. Use when the task gives a list of {id, description, input, output} entries (e.g. .npy/.npz inputs) and asks to compute each with JAX (mean reduction, vmap elementwise, grad of a loss, lax.scan RNN, jit MLP) and save .npy outputs. Provides a reusable end-to-end runner and validator over supplied inputs."
---

# JAX Task Bundle Runner

This skill turns a `problem.json` manifest of small JAX tasks into output
`.npy` files. Each manifest entry has `id`, `description`, `input` (a `.npy`
single array or `.npz` named archive), and `output` (a `.npy` destination).
Paths in the manifest are relative to the data base directory (the directory
containing `data/`), so resolve them against `base_dir`.

## Task -> computation mapping

The `id` field selects the computation (descriptions are human summaries):

- `basic_reduce`: mean of each row -> `jnp.mean(x, axis=1)`, output shape `(rows,)`.
- `map_square`: square each element via `vmap`, output same shape as input.
- `grad_logistic`: gradient of the mean logistic loss wrt `w`. Inputs `x` `(N,d)`,
  `y` `(N,)` in `{±1}`, `w` `(d,)`. loss = `mean(log(1+exp(-y·(x·w))))`,
  output shape `(d,)`.
- `scan_rnn`: RNN forward via `lax.scan`. `h_t = tanh(Wh@h + Wx@x_t + b)`,
  carry hidden state, output the per-timestep hidden states, shape `(T, hidden)`.
- `jit_mlp`: 2-layer MLP, `@jit`. `h = relu(X@W1 + b1)`, `out = h@W2 + b2`,
  output shape `(N, W2.shape[1])`.

All functions keep the input dtype (float32) and materialize device arrays to
NumPy before saving. The mapping is keyed by `id`; if a new `id` appears, add
a helper and register it in `_TASK_FUNCS`.

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-jax-tasks/scripts")
from utils import run_all, validate_outputs

problem_path = "/app/problem.json"
base_dir = "/app"          # manifest input/output paths are relative to here
out_dir = "/app"           # write outputs next to data/ (matches manifest)

results = run_all(problem_path, base_dir, out_dir)
for pid, path in results:
    print(pid, "->", path)

errors = validate_outputs(problem_path, base_dir, out_dir)
if errors:
    raise SystemExit("validation failed:\n" + "\n".join(errors))
print("all outputs validated")
```

## Helper functions (scripts/utils.py)

- `basic_reduce(x)` -> row means.
- `map_square(x)` -> elementwise square via `vmap`.
- `grad_logistic(x, y, w)` -> `jax.grad` of mean logistic loss.
- `scan_rnn(seq, init, Wx, Wh, b)` -> `lax.scan` RNN, returns `(T, hidden)`.
- `jit_mlp(X, W1, b1, W2, b2)` -> `@jit` 2-layer MLP forward.
- `run_all(problem_path, base_dir, out_dir=None)` -> orchestrates all tasks, saves outputs.
- `validate_outputs(problem_path, base_dir, out_dir=None)` -> reopens outputs, checks
  existence, finiteness, and per-task shape invariants; returns a list of error strings.

## Validation invariants

`validate_outputs` proves behavior (not just file presence): every output must
exist, be finite, and match the shape implied by the task description and the
loaded input shapes. Fix logic in `scripts/utils.py` and re-run `run_all` rather
than editing output files directly.
