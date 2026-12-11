---
name: evo-simpo-loss
description: "Implement and verify the SimPO (Simple Preference Optimization) loss for an NLP repo. Use when reproducing a SimPO/DPO-style preference-optimization loss, computing losses from fixed average log-probability tensors, setting up the SimPO training environment, or generating a loss.npz deliverable from a unit test with fixed inputs."
---

# SimPO Loss Reproduction

Reproduce the `simpo_loss` of a `SimPOTrainer` and produce a reproducible loss
artifact from fixed input tensors.

## The loss (public formula)

The inputs to `simpo_loss` are **already per-token average log probabilities**
(length normalization is applied upstream by `get_batch_logps` with
`average_log_prob=True`). Do NOT re-normalize by length inside the loss.

Given `policy_chosen_logps`, `policy_rejected_logps` (shape `(batch,)`):

- `gamma = gamma_beta_ratio * beta`  (the config stores the *ratio*, not gamma)
- `chosen_rewards   = beta * policy_chosen_logps`
- `rejected_rewards = beta * policy_rejected_logps`
- `logits = beta * (policy_chosen_logps - policy_rejected_logps)`
- sigmoid loss: `losses = -log_sigmoid(logits - gamma)`
- hinge loss:   `losses = relu(1 - (logits - gamma))`  (no label smoothing)
- label smoothing (sigmoid only, `eps>0`):
  `losses = (1-eps)*losses + eps * (-log_sigmoid(-logits - gamma))`

Return `(losses, chosen_rewards, rejected_rewards)`.

`F.logsigmoid(x) = log(1/(1+exp(-x)))`, so `-F.logsigmoid(z)` is the stable
negative log-sigmoid. Use `F.logsigmoid`, not `torch.log(torch.sigmoid(...))`.

## Environment setup (gotchas)

Pin to the repo's `environment.yml` versions (CPU torch is fine). Two common
import failures and their fixes:

- `No module named 'rich'` -> `pip install rich` (trl needs it).
- `No module named 'pkg_resources'` -> modern setuptools removed it; run
  `pip install 'setuptools<71'` so `pkg_resources` is available (wandb 0.13.x uses it).

Install: `pip install torch==2.2.2 --index-url https://download.pytorch.org/whl/cpu`
then `pip install transformers==4.44.2 trl==0.9.6 accelerate==0.29.2 datasets==2.18.0 peft==0.7.1 wandb==0.13.11 numpy==1.26.4 rich` and `pip install 'setuptools<71'`.

## End-to-end procedure (run this first)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-simpo-loss/scripts")
from utils import run_unit_test_and_save, validate_losses
import torch

repo_root = "/root/SimPO"
tensor_dir = f"{repo_root}/unit_test/tensors"
npz = "/root/loss.npz"

losses = run_unit_test_and_save(repo_root, tensor_dir, npz)
print("saved", losses.shape, "mean", float(losses.mean()))

# Validate the deliverable against the reference implementation.
chosen = torch.load(f"{tensor_dir}/policy_chosen_logps.pt")
rejected = torch.load(f"{tensor_dir}/policy_rejected_logps.pt")
# Defaults from SimPOConfig: beta=2.0, gamma_beta_ratio=0.25, sigmoid, label_smoothing=0
validate_losses(npz, chosen, rejected, beta=2.0, gamma_beta_ratio=0.25,
                loss_type="sigmoid", label_smoothing=0.0)
print("validation OK")
```

## Workflow

1. Implement `simpo_loss` in the repo's trainer using the formula above (small,
   pure, parameterized by the config attributes `beta`, `gamma_beta_ratio`,
   `loss_type`, `label_smoothing`).
2. Run the repo's unit test (or `run_unit_test_and_save`) to write `loss.npz`
   with key `losses`.
3. Validate with `validate_losses` (fails closed on mismatch).
4. Log `python -VV` and `python -m pip freeze` to the requested info file.

## Unit-testable functions

- `compute_gamma(beta, gamma_beta_ratio)` -> margin
- `simpo_loss_values(chosen, rejected, beta, gamma_beta_ratio, loss_type, label_smoothing)` -> reference (losses, chosen_rewards, rejected_rewards)
- `run_unit_test_and_save(repo_root, tensor_dir, output_npz)` -> end-to-end
- `validate_losses(npz_path, chosen, rejected, ...)` -> reopen & check invariants
