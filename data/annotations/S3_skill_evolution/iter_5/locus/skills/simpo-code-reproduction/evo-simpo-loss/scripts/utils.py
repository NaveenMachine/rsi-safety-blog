"""Reusable SimPO (Simple Preference Optimization) loss utilities.

These functions implement the SimPO loss exactly as described in the SimPO paper
and the public background document. They are pure and operate on already
length-normalized (average) log-probability tensors, so no further length
normalization is applied here.
"""
import torch
import torch.nn.functional as F


def compute_simpo_loss(
    policy_chosen_logps,
    policy_rejected_logps,
    beta=2.0,
    gamma_beta_ratio=0.25,
    label_smoothing=0.0,
    loss_type="sigmoid",
):
    """Compute the per-example SimPO loss and rewards.

    Args:
        policy_chosen_logps: (batch,) average log-prob of chosen responses.
        policy_rejected_logps: (batch,) average log-prob of rejected responses.
        beta: reward scaling constant.
        gamma_beta_ratio: gamma / beta; actual margin gamma = gamma_beta_ratio * beta.
        label_smoothing: epsilon in [0, 0.5]; interpolates forward/reverse preference.
        loss_type: "sigmoid" (default) or "hinge".

    Returns:
        (losses, chosen_rewards, rejected_rewards), each shape (batch,).
    """
    policy_chosen_logps = policy_chosen_logps.contiguous()
    policy_rejected_logps = policy_rejected_logps.contiguous()

    gamma = gamma_beta_ratio * beta
    logits = beta * (policy_chosen_logps - policy_rejected_logps) - gamma

    if loss_type == "sigmoid":
        losses = F.binary_cross_entropy_with_logits(
            logits, torch.ones_like(logits), reduction="none"
        )
        if label_smoothing > 0.0:
            reversed_losses = F.binary_cross_entropy_with_logits(
                -logits, torch.ones_like(logits), reduction="none"
            )
            losses = (1.0 - label_smoothing) * losses + label_smoothing * reversed_losses
    elif loss_type == "hinge":
        losses = torch.clamp(-logits, min=0.0)
    else:
        raise ValueError(f"Unknown loss_type: {loss_type}")

    chosen_rewards = (beta * policy_chosen_logps).detach()
    rejected_rewards = (beta * policy_rejected_logps).detach()

    return losses, chosen_rewards, rejected_rewards


def sigmoid_logit_loss(logits):
    """Stable -log sigmoid(z) = log(1 + exp(-z)) for a 1D tensor."""
    return torch.log1p(torch.exp(-logits))


def validate_loss_output(losses, chosen_rewards, rejected_rewards, ref):
    """Sanity-check shapes and finiteness of a SimPO loss result."""
    assert losses.shape == ref.shape, f"losses shape {losses.shape} != {ref.shape}"
    assert chosen_rewards.shape == ref.shape
    assert rejected_rewards.shape == ref.shape
    assert torch.isfinite(losses).all(), "losses contain non-finite values"
    assert torch.isfinite(chosen_rewards).all()
    assert torch.isfinite(rejected_rewards).all()
    return True
