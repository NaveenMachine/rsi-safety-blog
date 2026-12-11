"""Validator for the SimPO loss deliverable.

Reopens the produced .npz and checks instruction-level invariants:
  - the "losses" key exists
  - shape matches the fixed input batch (100,)
  - dtype is floating point
  - values are finite
  - values are non-negative (negative log-sigmoid / hinge are >= 0)
  - values match an independent recomputation from the raw tensors within tolerance
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from simpo import simpo_loss as reference_simpo_loss


def validate(npz_path: str, repo_root: str, rtol: float = 1e-5, atol: float = 1e-5) -> dict:
    repo_root = Path(repo_root)
    data = np.load(npz_path)
    assert "losses" in data, "missing 'losses' key in npz"
    losses = data["losses"]
    assert losses.dtype.kind == "f", f"losses dtype {losses.dtype} not float"
    assert np.all(np.isfinite(losses)), "losses contain non-finite values"
    assert np.all(losses >= -1e-6), "losses must be non-negative"

    tdir = repo_root / "unit_test" / "tensors"
    chosen = torch.load(tdir / "policy_chosen_logps.pt")
    rejected = torch.load(tdir / "policy_rejected_logps.pt")
    assert losses.shape == tuple(chosen.shape), f"shape {losses.shape} != {tuple(chosen.shape)}"

    hp = {
        "beta": 2.0,
        "gamma_beta_ratio": 0.25,
        "label_smoothing": 0.0,
        "loss_type": "sigmoid",
    }
    ref_losses, _, _ = reference_simpo_loss(chosen, rejected, **hp)
    ref = ref_losses.detach().cpu().numpy()
    assert np.allclose(losses, ref, rtol=rtol, atol=atol), (
        f"losses do not match reference; max abs diff {np.max(np.abs(losses - ref))}"
    )
    return {"ok": True, "shape": losses.shape, "mean": float(losses.mean())}
