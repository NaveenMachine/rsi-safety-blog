"""Reusable SimPO preference-optimization loss utilities.

The SimPO loss (from the SimPO paper) operates on ALREADY length-normalized
average log probabilities (per-token averages) produced upstream. The loss
function itself only needs to:
  1. Scale the average log-probs by beta to form rewards.
  2. Form the chosen - rejected reward difference.
  3. Subtract the target margin gamma (gamma = gamma_beta_ratio * beta).
  4. Apply the loss (sigmoid = -log sigmoid, or hinge = max(0, -diff + gamma)).

No additional length normalization is applied here.
"""
from __future__ import annotations

import os
import sys
from typing import Optional, Tuple

import torch
import torch.nn.functional as F


def compute_gamma(gamma_beta_ratio: float, beta: float) -> float:
    """Recover the actual margin gamma from the stored ratio gamma/beta."""
    return gamma_beta_ratio * beta


def simpo_loss(
    policy_chosen_logps: torch.Tensor,
    policy_rejected_logps: torch.Tensor,
    beta: float = 2.0,
    gamma_beta_ratio: float = 0.25,
    loss_type: str = "sigmoid",
    label_smoothing: float = 0.0,
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute per-example SimPO loss and rewards.

    Args:
        policy_chosen_logps: (batch_size,) average log-prob of chosen responses.
        policy_rejected_logps: (batch_size,) average log-prob of rejected responses.
        beta: reward scaling factor.
        gamma_beta_ratio: margin-to-beta ratio; gamma = gamma_beta_ratio * beta.
        loss_type: "sigmoid" (default) or "hinge".
        label_smoothing: epsilon in [0, 1]; interpolates forward/reverse directions.

    Returns:
        (losses, chosen_rewards, rejected_rewards) each of shape (batch_size,).
        Rewards are detached (diagnostic only).
    """
    if policy_chosen_logps.shape != policy_rejected_logps.shape:
        raise ValueError("chosen and rejected logps must have the same shape")

    gamma = compute_gamma(gamma_beta_ratio, beta)

    # Rewards (diagnostic, detached).
    chosen_rewards = (beta * policy_chosen_logps).detach()
    rejected_rewards = (beta * policy_rejected_logps).detach()

    if loss_type == "sigmoid":
        # -log sigmoid(z) == softplus(-z), z = beta*(chosen - rejected) - gamma
        logits = beta * (policy_chosen_logps - policy_rejected_logps) - gamma
        losses = F.softplus(-logits)
        if label_smoothing > 0:
            logits_rev = beta * (policy_rejected_logps - policy_chosen_logps) - gamma
            losses = (
                (1.0 - label_smoothing) * losses
                + label_smoothing * F.softplus(-logits_rev)
            )
    elif loss_type == "hinge":
        losses = torch.clamp(
            -beta * (policy_chosen_logps - policy_rejected_logps) + gamma, min=0.0
        )
    else:
        raise ValueError(f"Unknown loss_type: {loss_type}")

    return losses, chosen_rewards, rejected_rewards


def run_trainer_loss(
    repo_root: str,
    tensor_dir: str,
    output_npz: str,
    model_id: str = "sshleifer/tiny-gpt2",
    beta: float = 2.0,
    gamma_beta_ratio: float = 0.25,
    loss_type: str = "sigmoid",
    label_smoothing: float = 0.0,
) -> torch.Tensor:
    """End-to-end: instantiate SimPOTrainer, compute loss on the fixed tensors,
    and save to output_npz under key 'losses'.

    Discovers the tensor files at runtime from tensor_dir (which must contain
    policy_chosen_logps.pt and policy_rejected_logps.pt).
    """
    sys.path.insert(0, repo_root)
    os.chdir(repo_root)

    from scripts.simpo_config import SimPOConfig
    from scripts.simpo_trainer import SimPOTrainer

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")

    config = SimPOConfig(
        output_dir=os.path.join(repo_root, "simpo_output"),
        beta=beta,
        gamma_beta_ratio=gamma_beta_ratio,
        loss_type=loss_type,
        label_smoothing=label_smoothing,
    )
    trainer = SimPOTrainer(model=model_id, args=config)

    chosen = torch.load(os.path.join(tensor_dir, "policy_chosen_logps.pt")).to(device)
    rejected = torch.load(os.path.join(tensor_dir, "policy_rejected_logps.pt")).to(device)

    losses, chosen_rewards, rejected_rewards = trainer.simpo_loss(chosen, rejected)

    npz_path = os.path.abspath(output_npz)
    torch.save(losses.detach().cpu(), npz_path + ".pt.bak")
    import numpy as np

    np.savez(npz_path, losses=losses.detach().cpu().numpy())
    return losses.detach().cpu()


def validate_loss_npz(
    npz_path: str,
    tensor_dir: str,
    beta: float = 2.0,
    gamma_beta_ratio: float = 0.25,
    loss_type: str = "sigmoid",
    label_smoothing: float = 0.0,
    atol: float = 1e-5,
) -> bool:
    """Reopen the deliverable and check instruction-level invariants:
    - file exists and has key 'losses'
    - shape matches input tensor shape
    - values match an independent recomputation of the SimPO formula
    """
    import numpy as np

    if not os.path.exists(npz_path):
        raise FileNotFoundError(f"missing output {npz_path}")
    data = np.load(npz_path)
    if "losses" not in data:
        raise ValueError("'losses' key missing from npz")
    saved = data["losses"]

    chosen = torch.load(os.path.join(tensor_dir, "policy_chosen_logps.pt")).numpy()
    rejected = torch.load(os.path.join(tensor_dir, "policy_rejected_logps.pt")).numpy()

    if saved.shape != chosen.shape:
        raise ValueError(f"shape mismatch: saved {saved.shape} vs input {chosen.shape}")

    ref = simpo_loss(
        torch.as_tensor(chosen, dtype=torch.float32),
        torch.as_tensor(rejected, dtype=torch.float32),
        beta=beta,
        gamma_beta_ratio=gamma_beta_ratio,
        loss_type=loss_type,
        label_smoothing=label_smoothing,
    )[0].numpy()

    if not np.allclose(saved, ref, atol=atol, rtol=0):
        diff = float(np.max(np.abs(saved - ref)))
        raise ValueError(f"loss values deviate from reference (max abs diff {diff})")

    if np.any(np.isnan(saved)) or np.any(np.isinf(saved)):
        raise ValueError("loss contains NaN/Inf")
    return True
