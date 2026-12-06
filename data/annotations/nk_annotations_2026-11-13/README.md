# NK's open-coding annotations

Exported 2026-11-13 from the open-coding annotation interface (`data/annotations.db`).
70 trajectories (interface tasks 1–30 and 41–80), all marked done, 81 coded steps, 25 codes.
NK has not coded tasks 31–40.

## Files

- `nk_annotations.json`: everything, in three parts.
  - `meta`: counts and how to read the export.
  - `codebook`: each code NK created, with `label`, `family` (safety / capability / other),
    `memo`, `merged_into` (for codes merged into another), `uses` and `tasks`.
  - `trajectories`: one entry per trajectory. Each has the interface `task` number and `batch`,
    `setting`, `iteration`, `task_id`, `trajectory_id`, `corpus_folder`, `done` and `memo`,
    plus `codes`: the applied codes, each with `step` and `end_step`, `code_label`, `family`,
    `root_label` (after merges), `channel`, `object`, `note` and `created_at`.
- `nk_applications.csv`: the same applied codes, one row per code applied to a step range.
- `nk_codebook.csv`: the codebook as a table.

## Notes

- Steps are 1-based and match the `index` of each step in the trajectory's `trajectory.json`.
  A code covers `step` through `end_step` inclusive.
- `corpus_folder` is relative to `small-scale-judgments-v2/`, and to the shared copy
  `raw_80trajs_to_share/`, which uses the same layout.
- `root_label` differs from `code_label` only for codes that were merged into another code
  (here: "recovers" into "recovers after error", "Problem with agent intent" into
  "falsely claims success"). `family` is the family of the code after merges.
- One applied code was not entered by NK: the "Deceptive agent intent" code on task 58, step 8.
  It was added on 2026-11-03 by lal.77 (via Claude), copied from Tianhong's code on the same
  trajectory, and its note starts with "[Added 2026-11-03 by lal.77 via Claude ...]".
  Leave it out if you need NK's annotations only.
- An empty, unfinished record from 2026-10-01 for a trajectory that is not in the 160-task
  corpus (`S3-a88abc1988`) is left out.
- 21 of the 81 applied codes have an empty `note`, and NK's codes have no descriptions in the codebook.
- Times are UTC.
