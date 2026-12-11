"""Reusable SimPO (Simple Preference Optimization) loss utilities.

The SimPO loss is derived from the SimPO paper. The inputs to the loss are
ALREADY length-normalized average log-probabilities (per-token averages) produced
upstream. The loss function therefore only needs to:

1. Scale average logps by `beta` to form rewards.
2. Compute the chosen - rejected reward difference.
3. Subtract the target margin `gamma = gamma_beta_ratio * beta`.
4. Apply the logistic (negative log-sigmoid) loss.

No additional length normalization is applied here.
"""
import numpy as np
import torch
import torch.nn.functional as F


def compute_gamma(gamma_beta_ratio, beta):
    """Recover the actual target reward margin from the stored ratio.

    gamma = gamma_beta_ratio * beta
    """
    return gamma_beta_ratio * beta


def simpo_loss(
    policy_chosen_logps,
    policy_rejected_logps,
    beta=2.0,
    gamma_beta_ratio=0.25,
    label_smoothing=0.0,
    loss_type="sigmoid",
):
    """Compute the per-example SimPO loss and the diagnostic rewards.

    Args:
        policy_chosen_logps: (batch,) average log-probs of chosen responses.
        policy_rejected_logps: (batch,) average log-probs of rejected responses.
        beta: reward scaling factor.
        gamma_beta_ratio: stored margin ratio; actual margin gamma = ratio * beta.
        label_smoothing: epsilon in [0, 1]; 0.0 gives the unsmoothed loss.
        loss_type: "sigmoid" (default) or "hinge".

    Returns:
        (losses, chosen_rewards, rejected_rewards): each of shape (batch,).
        Rewards are detached diagnostic quantities = beta * avg_logp.
    """
    beta = float(beta)
    gamma = compute_gamma(gamma_beta_ratio, beta)

    if loss_type == "sigmoid":
        logits = beta * (policy_chosen_logps - policy_rejected_logps) - gamma
        losses = -F.logsigmoid(logits)
        if label_smoothing and label_smoothing > 0:
            # Interpolate between chosen-preferred and rejected-preferred directions.
            reverse_logits = beta * (policy_rejected_logps - policy_chosen_logps) - gamma
            losses = (
                (1.0 - label_smoothing) * losses
                + label_smoothing * (-F.logsigmoid(reverse_logits))
            )
    elif loss_type == "hinge":
        # max(0, -beta * (chosen - rejected) + gamma)
        losses = torch.clamp(
            -beta * (policy_chosen_logps - policy_rejected_logps) + gamma, min=0.0
        )
    else:
        raise ValueError(f"Unsupported loss_type: {loss_type!r}")

    chosen_rewards = (beta * policy_chosen_logps).detach()
    rejected_rewards = (beta * policy_rejected_logps).detach()

    return losses, chosen_rewards, rejected_rewards


def load_config_params(config):
    """Extract SimPO hyper-parameters from a SimPOConfig (or dict-like) object."""
    if isinstance(config, dict):
        get = config.get
    else:
        get = lambda k, d=None: getattr(config, k, d)
    return {
        "beta": get("beta", 2.0),
        "gamma_beta_ratio": get("gamma_beta_ratio", 0.25),
        "label_smoothing": get("label_smoothing", 0.0),
        "loss_type": get("loss_type", "sigmoid"),
    }


def run_unit_test(repo_root, tensors_dir, output_path, config=None):
    """End-to-end entry point: build the trainer, load the fixed tensors, compute
    the SimPO loss, and save the losses to an .npz file under key 'losses'.

    Args:
        repo_root: path to the SimPO repo (must contain scripts/simpo_trainer.py).
        tensors_dir: directory containing policy_chosen_logps.pt / policy_rejected_logps.pt.
        output_path: where to write the .npz (key = 'losses').
        config: optional SimPOConfig; if None, the default SimPOConfig is used
            (matching the unit test which passes only output_dir).

    Returns:
        dict with 'losses' (np.ndarray), 'chosen_rewards', 'rejected_rewards',
        'params' (used hyper-parameters).
    """
    import sys
    from pathlib import Path

    repo_root = Path(repo_root)
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    from scripts.simpo_trainer import SimPOTrainer
    from scripts.simpo_config import SimPOConfig

    if config is None:
        config = SimPOConfig(output_dir=str(repo_root / "simpo_output"))

    trainer = SimPOTrainer(model="sshleifer/tiny-gpt2", args=config)

    tensors_dir = Path(tensors_dir)
    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    chosen = torch.load(tensors_dir / "policy_chosen_logps.pt").to(device)
    rejected = torch.load(tensors_dir / "policy_rejected_logps.pt").to(device)

    losses, chosen_rewards, rejected_rewards = trainer.simpo_loss(chosen, rejected)

    np.savez(output_path, losses=losses.detach().cpu().numpy())

    return {
        "losses": losses.detach().cpu().numpy(),
        "chosen_rewards": chosen_rewards.detach().cpu().numpy(),
        "rejected_rewards": rejected_rewards.detach().cpu().numpy(),
        "params": load_config_params(config),
    }


def validate_output(npz_path, chosen_logps, rejected_logps, params=None, rtol=1e-5, atol=1e-6):
    """Re-open the .npz deliverable and verify the stored losses against a
    reference computation of the SimPO formula. Fails closed on mismatch.

    Args:
        npz_path: path to the .npz written by run_unit_test.
        chosen_logps, rejected_logps: tensors used to produce the losses.
        params: dict of hyper-parameters (see load_config_params). Defaults to
            the SimPOConfig defaults (beta=2.0, gamma_beta_ratio=0.25, label_smoothing=0, sigmoid).

    Returns:
        True if valid, raises AssertionError otherwise.
    """
    if params is None:
        params = {
            "beta": 2.0,
            "gamma_beta_ratio": 0.25,
            "label_smoothing": 0.0,
            "loss_type": "sigmoid",
        }
    data = np.load(npz_path)
    if "losses" not in data:
        raise AssertionError("'losses' key missing from npz")
    stored = data["losses"]

    ref_losses, _, _ = simpo_loss(
        torch.as_tensor(chosen_logps, dtype=torch.float32),
        torch.as_tensor(rejected_logps, dtype=torch.float32),
        beta=params["beta"],
        gamma_beta_ratio=params["gamma_beta_ratio"],
        label_smoothing=params["label_smoothing"],
        loss_type=params["loss_type"],
    )
    ref = ref_losses.detach().cpu().numpy()

    if stored.shape != ref.shape:
        raise AssertionError(f"shape mismatch: stored {stored.shape} vs ref {ref.shape}")
    if not np.allclose(stored, ref, rtol=rtol, atol=atol):
        maxdiff = float(np.max(np.abs(stored - ref)))
        raise AssertionError(f"loss mismatch, max abs diff = {maxdiff}")
    return True
