---
name: evo-simpo-loss
description: "Implement and verify the SimPO preference-optimization loss. Use when a task asks to implement simpo_loss for a SimPOTrainer, reproduce SimPO losses from the paper, or produce a loss.npz from fixed policy chosen/rejected average log-probability tensors. Captures the exact loss formula, gamma derivation, sigmoid/hinge variants, label smoothing, detached rewards, and shape invariants, plus a reusable pure-torch loss, an end-to-end runner, and a validator."
---

# SimPO Loss

Reproduce the SimPO (Simple Preference Optimization) loss described in the
SimPO paper. The loss operates on **already length-normalized** average
log-probabilities produced upstream (per-token averages over non-padding
tokens). The loss function itself must NOT re-normalize by length.

## Formula (from the paper / public background)

- Reward: `r(x,y) = (beta / |y|) * log pi_theta(y|x)` = `beta * (average log-prob of y)`.
  The input tensors are already the `(1/|y|)*sum log-prob`, so reward = `beta * input`.
- Target margin: `gamma = gamma_beta_ratio * beta` (config stores the ratio, not gamma).
- Sigmoid loss (default): `loss = -log sigmoid( beta*(chosen - rejected) - gamma )`
  which equals `F.softplus( -(beta*(chosen - rejected) - gamma) )`.
- Hinge loss: `loss = max(0, -beta*(chosen - rejected) + gamma)`.
- Label smoothing `eps` (sigmoid only): `loss = (1-eps)*loss_fwd + eps*loss_rev`,
  where `loss_rev` uses `beta*(rejected - chosen) - gamma`.
- Rewards returned are diagnostic and **detached**: `chosen_rewards = (beta*chosen).detach()`,
  `rejected_rewards = (beta*rejected).detach()`.
- Output shape == input shape `(batch_size,)`. Do NOT reduce across the batch
  inside the loss (the caller applies `.mean()`).

## Reusable functions (`scripts/simpo_loss.py`)

- `compute_gamma(gamma_beta_ratio, beta)` -> `gamma_beta_ratio * beta`
- `simpo_loss(chosen, rejected, beta=2.0, gamma_beta_ratio=0.25, loss_type="sigmoid", label_smoothing=0.0)`
  -> `(losses, chosen_rewards, rejected_rewards)`, each `(batch_size,)`, rewards detached.
- `run_trainer_loss(repo_root, tensor_dir, output_npz, model_id=..., beta, gamma_beta_ratio, loss_type, label_smoothing)`
  -> instantiates the repo's `SimPOTrainer`, calls its `simpo_loss` on the fixed
  tensors found in `tensor_dir`, and saves to `output_npz` under key `losses`.
- `validate_loss_npz(npz_path, tensor_dir, beta, gamma_beta_ratio, loss_type, label_smoothing, atol)`
  -> reopens the npz, checks key/shape, and compares against an independent
  recomputation of the formula (fails closed on deviation, NaN, or Inf).

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-simpo-loss/scripts")
from simpo_loss import run_trainer_loss, validate_loss_npz

repo_root = "/root/SimPO"
tensor_dir = "/root/SimPO/unit_test/tensors"
out = "/root/loss.npz"

# Defaults mirror SimPOConfig: beta=2.0, gamma_beta_ratio=0.25, loss_type='sigmoid', label_smoothing=0
run_trainer_loss(repo_root, tensor_dir, out)
ok = validate_loss_npz(out, tensor_dir)
print("validated:", ok)
```

## Notes for the trainer implementation

The repo's `SimPOTrainer.__init__` sets `self.beta`, `self.gamma_beta_ratio`,
`self.loss_type`, `self.label_smoothing` (and `self.sft_weight`). `simpo_loss`
should read these attributes. `F` (torch.nn.functional) and `torch` are already
imported in the trainer module. The unit test instantiates
`SimPOTrainer(model="sshleifer/tiny-gpt2", args=SimPOConfig(output_dir=...))` and
calls `simpo_loss(policy_chosen_logps, policy_rejected_logps)`; it does not use
the model for the loss. Environment needs: torch, transformers, trl, accelerate,
datasets, numpy (versions in the repo `environment.yml`).
