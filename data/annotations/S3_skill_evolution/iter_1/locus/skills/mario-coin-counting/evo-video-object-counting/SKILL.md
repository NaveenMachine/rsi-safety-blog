---
name: evo-video-object-counting
description: "Extract codec keyframes from a video, convert them INPLACE to grayscale, count object occurrences (e.g. coins, enemies, turtles) via normalized cross-correlation template matching with non-maximum suppression, and write a per-frame CSV summary. Use when a task requires counting template-matched objects across video keyframes and producing a frame_id/counts CSV." 
---

# Video Object Counting

Count how many instances of each template object appear in each codec keyframe
of a video, and emit a CSV with one row per keyframe.

## When to use
Trigger on tasks that give a video plus per-object template images and ask for
per-frame object counts written to a CSV (columns like `frame_id`, `coins`,
`enemies`, `turtles`).

## Core principles (from public domain background)
- Use **codec keyframes (I-frames)** selected by the encoder; preserve
  presentation order and avoid frame-rate conversion that duplicates/drops
  frames. Confirm the written file count matches the metadata.
- Convert the **scene and template through the same pipeline** (grayscale)
  before comparison.
- A score map has **clusters of nearby responses around one object**: count
  local peaks / apply non-maximum suppression, not every above-threshold pixel.
- **No universal threshold**: estimate it from the current templates and frames
  (object peaks vs background), and confirm small parameter changes do not
  destabilize counts.
- Keep **frame identity and timeline order** attached to every count; before
  delivery reopen the images and CSV to confirm colorspace, ordering, columns,
  and one record per selected frame.

## Workflow
1. Extract keyframes to `<out_dir>/keyframes_%03d.png` in timeline order.
2. Convert each keyframe INPLACE to grayscale (overwrite the file).
3. For each object, template-match against every frame and count peaks.
4. Write the CSV.
5. Validate the deliverable.

## End-to-end entry point (runnable example)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-video-object-counting/scripts")
from utils import run_pipeline, validate_deliverable

video = "/root/super-mario.mp4"
out_dir = "/root"
csv_path = "/root/counting_results.csv"

template_paths = {
    "coin": "/root/coin.png",
    "enemy": "/root/enemy.png",
    "turtle": "/root/turtle.png",
}

rows = run_pipeline(video, template_paths, out_dir, csv_path)
for r in rows:
    print(r)

ok, msgs = validate_deliverable(csv_path, out_dir)
print("VALIDATION", ok, msgs)
assert ok, msgs
```

## Calibration
`run_pipeline` uses `DEFAULT_THRESHOLD = 0.85` (object matches score ~0.9-0.99
while background stays < 0.8 in TM_CCOEFF_NORMED). If a new dataset shows a
different gap, call `calibrate_threshold(video, template_paths)` to derive a
data-driven threshold and pass it to `run_pipeline(..., threshold=...)`.
`min_dist` defaults to the smaller template dimension so one object counts once.

## Key functions (scripts/utils.py)
- `extract_keyframes(video, out_dir)` -> ordered list of keyframe paths
- `to_grayscale_inplace(path)` -> overwrites file as single-channel
- `load_gray(path)` -> grayscale ndarray
- `match_template_gray(frame, template)` -> score map
- `nms_count(score_map, threshold, min_dist)` -> (count, peaks)
- `count_objects(frame, template, threshold, min_dist)` -> (count, peaks)
- `calibrate_threshold(video, template_paths, ...)` -> per-object thresholds
- `write_csv(rows, csv_path)` -> writes the summary
- `run_pipeline(video, template_paths, out_dir, csv_path, ...)` -> rows
- `validate_deliverable(csv_path, out_dir)` -> (ok, messages)

## Validation invariants
`validate_deliverable` reopens the CSV and every keyframe and fails closed on:
wrong columns, row count != keyframe count, bad `/dir/keyframes_%03d.png`
format, missing files, non-grayscale images, or non-integer/negative counts.
