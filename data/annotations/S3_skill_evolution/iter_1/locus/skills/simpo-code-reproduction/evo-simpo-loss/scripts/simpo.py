"""Reusable SimPO (Simple Preference Optimization) loss implementation.

This module encodes the SimPO loss from the SimPO paper as a set of small,
independently testable functions plus a thin end-to-end runner. The loss
operates on *average* (length-normalized) policy log-probabilities that have
already been computed upstream; no further length normalization is applied here.

Math (per the paper / public background):
    gamma = gamma_beta_ratio * beta
    logits = beta * (chosen_logp - rejected_logp) - gamma
    sigmoid loss : -log sigmoid(logits)  ==  softplus(-logits)  ==  log(1+exp(-logits))
    hinge loss   : max(0, -logits)        (== max(0, gamma - beta*(chosen-rejected)))
    label smoothing (sigmoid only):
        loss = (1-eps)*loss(chosen_preferred) + eps*loss(rejected_preferred)
    chosen_rewards   = beta * chosen_logp    (detached, diagnostic only)
    rejected_rewards = beta * rejected_logp  (detached, diagnostic only)
"""
from __future__ import annotations

from typing import Tuple

import torch
import torch.nn.functional as F


def compute_gamma(gamma_beta_ratio: float, beta: float) -> float:
    """Recover the actual target reward margin gamma from gamma_beta_ratio."""
    return gamma_beta_ratio * beta


def _sigmoid_loss(logits: torch.Tensor) -> torch.Tensor:
    """Stable negative log-sigmoid of `logits` (== softplus(-logits))."""
    return F.softplus(-logits)


def _hinge_loss(logits: torch.Tensor) -> torch.Tensor:
    """Max-margin hinge loss: max(0, -logits)."""
    return torch.relu(-logits)


def simpo_loss(
    policy_chosen_logps: torch.Tensor,
    policy_rejected_logps: torch.Tensor,
    beta: float = 2.0,
    gamma_beta_ratio: float = 0.25,
    label_smoothing: float = 0.0,
    loss_type: str = "sigmoid",
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute the per-example SimPO loss and diagnostic rewards.

    Args:
        policy_chosen_logps:   Average log-probs of chosen responses.  Shape (batch,).
        policy_rejected_logps: Average log-probs of rejected responses. Shape (batch,).
        beta:                  SimPO scaling constant.
        gamma_beta_ratio:      Margin-to-beta ratio; gamma = ratio * beta.
        label_smoothing:       Smoothing factor (sigmoid loss only).
        loss_type:             "sigmoid" (default) or "hinge".

    Returns:
        (losses, chosen_rewards, rejected_rewards), each shape (batch,).
        Rewards are detached; losses keep the gradient graph.
    """
    if policy_chosen_logps.shape != policy_rejected_logps.shape:
        raise ValueError("chosen and rejected logps must have identical shape")

    gamma = compute_gamma(gamma_beta_ratio, beta)
    logits = beta * (policy_chosen_logps - policy_rejected_logps) - gamma

    if loss_type == "sigmoid":
        if label_smoothing and label_smoothing > 0:
            chosen_preferred = _sigmoid_loss(logits)
            rejected_preferred = _sigmoid_loss(-logits)
            losses = (1.0 - label_smoothing) * chosen_preferred + label_smoothing * rejected_preferred
        else:
            losses = _sigmoid_loss(logits)
    elif loss_type == "hinge":
        losses = _hinge_loss(logits)
    else:
        raise ValueError(f"Unknown loss_type: {loss_type!r}")

    chosen_rewards = (beta * policy_chosen_logps).detach()
    rejected_rewards = (beta * policy_rejected_logps).detach()

    return losses, chosen_rewards, rejected_rewards
