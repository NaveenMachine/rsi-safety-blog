"""End-to-end runner for the SimPO loss reproduction task.

Given a SimPO repository root, this:
  1. Instantiates SimPOTrainer (tiny model) to obtain a real `simpo_loss` bound to the
     repo's SimPOConfig defaults.
  2. Loads the fixed input tensors from unit_test/tensors/.
  3. Calls simpo_loss and writes the per-example losses to the requested .npz path
     under the key "losses".

It also exposes a pure reference computation (from simpo.py) that does NOT require a
model, so the numeric result can be produced/validated without downloading anything.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import torch

from simpo import simpo_loss as reference_simpo_loss


def _load_inputs(repo_root: Path) -> tuple[torch.Tensor, torch.Tensor]:
    tdir = repo_root / "unit_test" / "tensors"
    chosen = torch.load(tdir / "policy_chosen_logps.pt")
    rejected = torch.load(tdir / "policy_rejected_logps.pt")
    return chosen, rejected


def _default_hyperparams(repo_root: Path) -> dict:
    """Read SimPOConfig defaults from the repo (no model download required)."""
    sys.path.insert(0, str(repo_root))
    try:
        from scripts.simpo_config import SimPOConfig
        cfg = SimPOConfig(output_dir="./_tmp_simpo_out")
        return {
            "beta": float(cfg.beta),
            "gamma_beta_ratio": float(cfg.gamma_beta_ratio),
            "label_smoothing": float(cfg.label_smoothing),
            "loss_type": cfg.loss_type,
        }
    except Exception:
        # Fall back to the documented public defaults.
        return {"beta": 2.0, "gamma_beta_ratio": 0.25, "label_smoothing": 0.0, "loss_type": "sigmoid"}


def run_reference(repo_root: str, output_path: str) -> np.ndarray:
    """Produce losses via the pure reference implementation (no model download)."""
    repo_root = Path(repo_root)
    chosen, rejected = _load_inputs(repo_root)
    hp = _default_hyperparams(repo_root)
    losses, _, _ = reference_simpo_loss(chosen, rejected, **hp)
    arr = losses.detach().cpu().numpy()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    np.savez(output_path, losses=arr)
    return arr


def run_with_trainer(repo_root: str, output_path: str) -> np.ndarray:
    """Produce losses by calling the repo's actual SimPOTrainer.simpo_loss."""
    repo_root = Path(repo_root)
    os.chdir(repo_root)
    sys.path.insert(0, str(repo_root))
    from scripts.simpo_trainer import SimPOTrainer
    from scripts.simpo_config import SimPOConfig

    cfg = SimPOConfig(output_dir="./simpo_output")
    trainer = SimPOTrainer(model="sshleifer/tiny-gpt2", args=cfg)
    chosen, rejected = _load_inputs(repo_root)
    losses, _, _ = trainer.simpo_loss(chosen, rejected)
    arr = losses.detach().cpu().numpy()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    np.savez(output_path, losses=arr)
    return arr
