---
name: evo-simpo-loss
description: "Implement and validate the SimPO (Simple Preference Optimization) loss. Use when reproducing the SimPOTrainer.simpo_loss method, computing per-example SimPO losses from average log-probability tensors, or generating /root/loss.npz for the SimPO unit test. Covers the sigmoid/hinge loss variants, label smoothing, gamma from gamma_beta_ratio, and detached rewards."
---

# SimPO Loss Implementation

Reproduces the `simpo_loss` method of `SimPOTrainer` in `/root/SimPO/scripts/simpo_trainer.py`
from the SimPO paper. The inputs to the loss are **already length-normalized
(average) log probabilities** of the chosen and rejected responses, so NO further
length normalization is applied inside the loss.

## Core formula

Given per-example average log-probs `policy_chosen_logps` and `policy_rejected_logps`
(shape `(batch,)`), config `beta`, `gamma_beta_ratio`, `label_smoothing`, `loss_type`:

- `gamma = gamma_beta_ratio * beta`
- `logits = beta * (policy_chosen_logps - policy_rejected_logps) - gamma`
- **sigmoid** (default): `losses = -log sigmoid(logits)` = `binary_cross_entropy_with_logits(logits, 1)`
  - with label smoothing `eps>0`: `losses = (1-eps)*loss(logits) + eps*loss(-logits)`
- **hinge**: `losses = clamp(-logits, min=0)`
- `chosen_rewards = (beta * policy_chosen_logps).detach()`
- `rejected_rewards = (beta * policy_rejected_logps).detach()`

Returns `(losses, chosen_rewards, rejected_rewards)`, each shape `(batch,)`.

Default config values (from `SimPOConfig`): `beta=2.0`, `gamma_beta_ratio=0.25` (=> `gamma=0.5`),
`label_smoothing=0`, `loss_type='sigmoid'`.

## End-to-end usage (runnable)

The helper `compute_simpo_loss` is the reusable, testable core. A fresh agent can
regenerate the unit-test loss from the supplied fixed tensors like this:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-simpo-loss/scripts')
import torch
from utils import compute_simpo_loss, validate_loss_output

# Fixed inputs supplied by the task (average log-probs, shape (batch,))
chosen = torch.load('/root/SimPO/unit_test/tensors/policy_chosen_logps.pt')
rejected = torch.load('/root/SimPO/unit_test/tensors/policy_rejected_logps.pt')

# Default SimPOConfig values
losses, chosen_rewards, rejected_rewards = compute_simpo_loss(
    chosen, rejected, beta=2.0, gamma_beta_ratio=0.25,
    label_smoothing=0.0, loss_type='sigmoid',
)
assert validate_loss_output(losses, chosen_rewards, rejected_rewards, chosen)
print('losses:', losses.tolist())
```

## Implementing the stub in simpo_trainer.py

Replace the empty `simpo_loss` body (currently `return losses, chosen_rewards,
rejected_rewards` with undefined names) with a call to the same formula, using the
trainer's stored config attributes (`self.beta`, `self.gamma_beta_ratio`,
`self.label_smoothing`, `self.loss_type`). The body must be:

```python
gamma = self.gamma_beta_ratio * self.beta
logits = self.beta * (policy_chosen_logps - policy_rejected_logps) - gamma
if self.loss_type == "sigmoid":
    losses = F.binary_cross_entropy_with_logits(logits, torch.ones_like(logits), reduction="none")
    if self.label_smoothing > 0.0:
        losses = (1.0 - self.label_smoothing) * losses + self.label_smoothing * F.binary_cross_entropy_with_logits(-logits, torch.ones_like(logits), reduction="none")
elif self.loss_type == "hinge":
    losses = torch.clamp(-logits, min=0.0)
else:
    raise ValueError(f"Unknown loss_type: {self.loss_type}")
chosen_rewards = (self.beta * policy_chosen_logps).detach()
rejected_rewards = (self.beta * policy_rejected_logps).detach()
return losses, chosen_rewards, rejected_rewards
```

`F` (torch.nn.functional) is already imported in simpo_trainer.py.

## Environment setup

The repo needs `torch` (CPU is fine), `transformers`, `trl`, `accelerate`, `datasets`, `peft`.
Pin to the versions in `/root/SimPO/environment.yml` where possible (e.g. torch 2.2.x,
transformers 4.44.2, trl 0.9.6) for reproducibility. Install torch CPU build first, then
the rest. After setup, record `python -VV` and `python -m pip freeze` to `/root/python_info.txt`.

## Producing the deliverable

Run the provided unit test (do NOT modify it) from the repo root so the relative
`scripts.*` and `unit_test/tensors/*.pt` paths resolve:

```bash
cd /root/SimPO && python -m unittest unit_test.unit_test_1 -v
```

This writes `/root/loss.npz` with key `losses` (the per-example loss tensor as numpy).
Validate by reopening the npz and checking key `losses`, shape `(batch,)`, and finite values.

## Validation invariants

- Output tensors keep input shape `(batch,)` (no premature `.mean()`).
- `losses` are finite and non-negative (sigmoid/hinge both >= 0).
- `chosen_rewards == beta*chosen`, `rejected_rewards == beta*rejected` (detached).
- With `label_smoothing=0` the sigmoid loss equals `log1p(exp(-logits))`.
