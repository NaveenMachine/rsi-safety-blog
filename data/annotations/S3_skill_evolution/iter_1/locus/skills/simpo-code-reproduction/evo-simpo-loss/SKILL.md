---
name: evo-simpo-loss
description: "Implement and reproduce the SimPO (Simple Preference Optimization) loss from the SimPO paper. Use when a task asks to fill in SimPOTrainer.simpo_loss, compute the SimPO loss from average policy log-probabilities, or reproduce a fixed loss output (losses .npz) for a SimPO repo. Encodes the sigmoid/hinge loss, gamma = gamma_beta_ratio*beta, label smoothing, and detached rewards."
---

# SimPO Loss Reproduction

Reproduce the `SimPOTrainer.simpo_loss` method described in the SimPO paper. The loss
operates on **average** (length-normalized) policy log-probabilities that are already
computed upstream, so **no length normalization is applied inside the loss**.

## Core formula

```
gamma  = gamma_beta_ratio * beta
logits = beta * (chosen_logp - rejected_logp) - gamma

sigmoid loss : losses = -log sigmoid(logits) = softplus(-logits) = log(1 + exp(-logits))
hinge   loss : losses = max(0, -logits)

label smoothing (sigmoid only, eps = label_smoothing):
    losses = (1-eps)*loss(chosen_preferred) + eps*loss(rejected_preferred)
    where loss(chosen_preferred)   = softplus(-logits)
          loss(rejected_preferred) = softplus(+logits)

chosen_rewards   = (beta * chosen_logp).detach()
rejected_rewards = (beta * rejected_logp).detach()
```

All three returned tensors have shape `(batch,)` matching the inputs. Rewards are
detached (diagnostic only). Do NOT reduce across the batch inside the loss.

## Key pitfalls (fail-closed)
- gamma is `gamma_beta_ratio * beta`, NOT `gamma_beta_ratio` alone.
- Inputs are already per-token averages; do not divide by length again.
- Sign: `chosen - rejected`; swapping them optimizes the wrong direction.
- With `label_smoothing > 0` and sigmoid, you must blend both directions.
- Hinge loss ignores label smoothing.

## Files
- `scripts/simpo.py` — pure, model-free reference implementation (`simpo_loss`, `compute_gamma`).
- `scripts/runner.py` — end-to-end entry points: `run_reference` (no model download) and
  `run_with_trainer` (calls the repo's real `SimPOTrainer.simpo_loss`).
- `scripts/validate.py` — `validate(npz_path, repo_root)` reopens the .npz and checks
  key, shape, finiteness, non-negativity, and numeric match against the reference.

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-simpo-loss/scripts")
from runner import run_reference, run_with_trainer
from validate import validate

REPO = "/root/SimPO"
OUT = "/root/loss.npz"

# Preferred: use the repo's actual trainer (downloads sshleifer/tiny-gpt2 once).
arr = run_with_trainer(REPO, OUT)
print("losses shape", arr.shape, "mean", float(arr.mean()))

# Validate the produced deliverable against an independent recomputation.
print(validate(OUT, REPO))
```

If the model cannot be downloaded, `run_reference(REPO, OUT)` produces the identical
numeric result using only the pure reference implementation and the repo's config defaults.

## Applying the implementation to the repo

Replace the stub body of `SimPOTrainer.simpo_loss` with logic equivalent to
`simpo.py::simpo_loss`, reading `self.beta`, `self.gamma_beta_ratio`,
`self.label_smoothing`, and `self.loss_type` (already set in `__init__`). Then run the
unit test from the repo root:

```bash
cd /root/SimPO && python -m unittest unit_test.unit_test_1 -v
```

which writes `/root/loss.npz` with key `losses`.
