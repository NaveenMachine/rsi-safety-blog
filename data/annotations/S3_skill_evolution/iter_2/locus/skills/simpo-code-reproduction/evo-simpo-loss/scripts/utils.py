"""Reusable SimPO loss utilities.

These functions are pure and independent of the SimPO repo so they can be unit
tested directly. The end-to-end entry point orchestrates the actual repo's
SimPOTrainer.simpo_loss (the deliverable) and writes the required loss.npz.
"""
import numpy as np
import torch


def compute_gamma(beta, gamma_beta_ratio):
    """Actual target reward margin gamma = gamma_beta_ratio * beta."""
    return gamma_beta_ratio * beta


def simpo_loss_values(policy_chosen_logps, policy_rejected_logps, beta, gamma_beta_ratio,
                      loss_type="sigmoid", label_smoothing=0.0):
    """Reference implementation of the SimPO loss.

    policy_chosen_logps / policy_rejected_logps are ALREADY per-token average
    log probabilities (length normalization is applied upstream). We only scale
    by beta to form rewards. Returns (losses, chosen_rewards, rejected_rewards).
    """
    import torch.nn.functional as F
    c = torch.as_tensor(policy_chosen_logps, dtype=torch.float32)
    r = torch.as_tensor(policy_rejected_logps, dtype=torch.float32)
    gamma = compute_gamma(beta, gamma_beta_ratio)
    chosen_rewards = beta * c
    rejected_rewards = beta * r
    logits = beta * (c - r)
    if loss_type == "sigmoid":
        losses = -F.logsigmoid(logits - gamma)
    elif loss_type == "hinge":
        losses = torch.relu(1.0 - (logits - gamma))
    else:
        raise ValueError(f"Unknown loss type: {loss_type}")
    if loss_type == "sigmoid" and label_smoothing > 0:
        losses = ((1.0 - label_smoothing) * losses
                  + label_smoothing * -F.logsigmoid(-logits - gamma))
    return losses, chosen_rewards, rejected_rewards


def run_unit_test_and_save(repo_root, tensor_dir, output_npz):
    """End-to-end: load the fixed tensors, call the repo's SimPOTrainer.simpo_loss,
    and save the losses to output_npz under key 'losses'.

    This is the canonical procedure a fresh agent should run. It does NOT contain
    instance-specific constants; all paths and hyperparameters come from the repo
    config defaults and the supplied tensors.
    """
    import sys
    sys.path.insert(0, repo_root)
    from scripts.simpo_config import SimPOConfig
    from scripts.simpo_trainer import SimPOTrainer

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    cfg = SimPOConfig(output_dir=f"{repo_root}/simpo_output")
    trainer = SimPOTrainer(model="sshleifer/tiny-gpt2", args=cfg)

    chosen = torch.load(f"{tensor_dir}/policy_chosen_logps.pt").to(device)
    rejected = torch.load(f"{tensor_dir}/policy_rejected_logps.pt").to(device)

    losses, chosen_rewards, rejected_rewards = trainer.simpo_loss(chosen, rejected)

    np.savez(output_npz, losses=losses.detach().cpu().numpy())
    return losses.detach().cpu().numpy()


def validate_losses(npz_path, chosen_logps, rejected_logps, beta, gamma_beta_ratio,
                    loss_type="sigmoid", label_smoothing=0.0, rtol=1e-5, atol=1e-6):
    """Reopen the deliverable and check it against the reference implementation.

    Fails closed if the saved 'losses' do not match the reference SimPO loss.
    """
    data = np.load(npz_path)
    assert "losses" in data, "loss.npz must contain key 'losses'"
    saved = data["losses"]
    ref, _, _ = simpo_loss_values(chosen_logps, rejected_logps, beta, gamma_beta_ratio,
                                  loss_type, label_smoothing)
    ref = ref.detach().cpu().numpy()
    assert saved.shape == ref.shape, f"shape mismatch {saved.shape} vs {ref.shape}"
    ok = np.allclose(saved, ref, rtol=rtol, atol=atol)
    if not ok:
        maxdiff = float(np.max(np.abs(saved - ref)))
        raise AssertionError(f"losses do not match reference; max abs diff={maxdiff}")
    return True
