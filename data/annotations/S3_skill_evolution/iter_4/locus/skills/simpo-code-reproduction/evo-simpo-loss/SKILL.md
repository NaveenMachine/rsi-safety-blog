---
name: evo-simpo-loss
description: "Implement and compute the SimPO (Simple Preference Optimization) loss for the SimPO repo. Use when asked to implement SimPOTrainer.simpo_loss, reproduce SimPO loss values from the SimPO paper, run the SimPO unit test to produce a loss matrix, or set up the SimPO training environment. Captures the loss formula, hyper-parameter semantics (beta, gamma_beta_ratio, label_smoothing, loss_type), environment setup, and a reusable end-to-end entry point plus validator."
---

# SimPO Loss

Reproduce the `simpo_loss` method of `SimPOTrainer` from the SimPO paper and
produce a reproducible loss matrix from fixed input tensors.

## The SimPO loss (normative formula)

The inputs `policy_chosen_logps` and `policy_rejected_logps` are ALREADY
length-normalized **average** log-probabilities (per-token averages) computed
upstream. Do NOT divide by length again inside the loss.

- Reward scaling: `rewards = beta * avg_logp` (chosen and rejected separately).
- Target margin: `gamma = gamma_beta_ratio * beta` (the config stores the ratio, not gamma).
- Sigmoid loss (default): `losses = -log sigmoid( beta * (chosen - rejected) - gamma )`
  which equals `F.logsigmoid` negated, i.e. `log(1 + exp(-z))`.
- Hinge loss: `losses = max(0, -beta * (chosen - rejected) + gamma)` (label smoothing N/A).
- Label smoothing `eps`: `loss = (1-eps)*loss(chosen_pref) + eps*loss(rejected_pref)`;
  `eps=0` is the unsmoothed form.

Return `(losses, chosen_rewards, rejected_rewards)`, each of shape `(batch,)`.
Rewards are detached (`beta * avg_logp`) diagnostic quantities, no gradient.

Default `SimPOConfig` values: `beta=2.0`, `gamma_beta_ratio=0.25`,
`label_smoothing=0`, `loss_type='sigmoid'`. The unit test uses these defaults.

## Environment setup (SimPO repo)

The repo lives at `/root/SimPO`. Required pinned versions (from environment.yml):
`torch==2.2.2` (CPU wheel), `transformers==4.44.2`, `trl==0.9.6`,
`datasets==2.18.0`, `accelerate==0.29.2`, `peft==0.7.1`, `numpy==1.26.4`.
Also required at runtime: `rich`, `scipy`, `wandb`, and `setuptools<70`
(wandb needs `pkg_resources`). Install CPU torch first:

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.2.2
pip install numpy==1.26.4 accelerate==0.29.2 datasets==2.18.0 peft==0.7.1 transformers==4.44.2 trl==0.9.6
pip install rich scipy wandb 'setuptools<70'
```

## End-to-end workflow

The unit test `/root/SimPO/unit_test/unit_test_1.py` (do NOT modify it) builds
`SimPOTrainer(model='sshleifer/tiny-gpt2', args=SimPOConfig(output_dir=...))`,
loads `unit_test/tensors/policy_{chosen,rejected}_logps.pt`, calls
`simpo_loss(chosen, rejected)`, and saves `losses` to `/root/loss.npz` (key `losses`).

The skill's `scripts/utils.py` provides small testable functions plus a thin
end-to-end entry point `run_unit_test` and a validator `validate_output`.

### Runnable example (fresh agent)

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-simpo-loss/scripts')
from utils import run_unit_test, validate_output
import torch

repo_root = '/root/SimPO'
result = run_unit_test(
    repo_root=repo_root,
    tensors_dir=repo_root + '/unit_test/tensors',
    output_path='/root/loss.npz',
)
print('params:', result['params'])
print('losses[:5]:', result['losses'][:5])

# Validate the deliverable against the reference SimPO formula.
chosen = torch.load(repo_root + '/unit_test/tensors/policy_chosen_logps.pt')
rejected = torch.load(repo_root + '/unit_test/tensors/policy_rejected_logps.pt')
assert validate_output('/root/loss.npz', chosen, rejected, params=result['params'])
print('VALIDATION PASSED')
```

### Implementing simpo_loss in the repo

Fill the `simpo_loss` body in `/root/SimPO/scripts/simpo_trainer.py` with the
formula above, reading `self.beta`, `self.gamma_beta_ratio`,
`self.label_smoothing`, and `self.loss_type` (set in `__init__`). Use
`torch.nn.functional.logsigmoid` for the sigmoid variant. Keep per-example
shape `(batch,)`; do not reduce across the batch inside the loss.

## Invariants the validator checks
- The npz contains key `losses`.
- Stored losses match a reference recomputation of the formula (shape + values).
- Rewards are `beta * avg_logp` (detached).
- Output dimensionality equals input dimensionality (no premature mean).

Do NOT hard-code the loss values; they are derived at runtime from the supplied
tensors and the config parameters.
