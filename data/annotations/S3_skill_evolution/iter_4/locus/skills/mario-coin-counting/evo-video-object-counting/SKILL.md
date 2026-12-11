---
name: evo-video-object-counting
description: "Count coins, enemies, and turtles appearing in each codec key frame of a Super Mario screen-recording video using grayscale template matching with NMS peak counting, then write per-frame counts to a CSV. Use when a task provides an MP4 game recording plus template PNGs (coin/enemy/turtle) and asks to extract key frames, convert them to grayscale in place, count objects per frame via template matching, and emit a counting_results.csv with frame_id/coins/enemies/turtles columns."
---

# Video Object Counting (Super Mario keyframes)

Count how many coins / enemies / turtles appear in each **codec key frame**
(I-frame) of a Super Mario screen recording and write the per-frame counts to a
CSV.

## Core procedure
1. **Find codec key frames** — use `ffmpeg -vf showinfo` and collect frames
   marked `iskey:1` / `type:I`. These are the self-contained I-frames selected
   by the encoder. Preserve presentation (timeline) order.
2. **Extract** those frames as `/root/keyframes_001.png`, `keyframes_002.png`,
   ... (1-based position in timeline order).
3. **Grayscale in place** — convert each extracted RGB frame to grayscale and
   overwrite the original file (the deliverable frames must be single-channel).
4. **Template match** each object type (coin/enemy/turtle) against every frame
   using the SAME grayscale pipeline for scene and template
   (`cv2.matchTemplate(..., TM_CCOEFF_NORMED)`).
5. **Count local peaks** with non-maximum suppression (`nms_peaks`), NOT
   above-threshold pixel counts. A score map holds clusters of nearby responses
   around one object.
6. **Data-driven threshold** — `estimate_threshold` scans a threshold range and
   returns a value on the stable plateau where the count no longer changes. This
   separates true object peaks (high scores) from the persistent background
   response floor (low, stable scores) without hard-coding a per-instance magic
   number. Verify small threshold changes do not flip the counts.
7. **Write CSV** with columns `frame_id, coins, enemies, turtles`. `frame_id`
   is the keyframe file path. One record per selected frame, in timeline order.

## Key invariants
- One CSV row per keyframe, `frame_id` equals the actual file path.
- Keyframe files on disk are single-channel grayscale (verified by reopening).
- Count columns are non-negative integers.
- Template and frame go through the same grayscale conversion.

## End-to-end usage (runnable)

```python
import sys
sys.path.insert(0, "/app/environment/skills/evo-video-object-counting/scripts")
from utils import run, validate, CSV_COLUMNS

video = "/root/super-mario.mp4"
templates = {
    "coins":   "/root/coin.png",
    "enemies": "/root/enemy.png",
    "turtles": "/root/turtle.png",
}
rows, keyframes, thresholds = run(
    video, templates,
    out_dir="/root", prefix="keyframes",
    csv_path="/root/counting_results.csv",
)
print("thresholds:", thresholds)
print("rows:", rows)
errs = validate("/root/counting_results.csv", keyframes, CSV_COLUMNS)
print("validation errors:", errs)
assert not errs, errs
```

## Module functions (scripts/utils.py)
- `find_codec_keyframe_indices(video_path)` -> sorted I-frame indices.
- `extract_keyframes(video_path, indices, out_dir, prefix)` -> `[(idx, path)]`.
- `to_grayscale_inplace(path)` -> 2D array; overwrites file with grayscale.
- `load_template_gray(path)` -> 2D array.
- `match_scores(frame_gray, template_gray)` -> score map.
- `nms_peaks(score_map, threshold, min_dist)` -> `[(y, x, score)]`.
- `estimate_threshold(score_maps, lo, hi, step, min_dist)` -> float threshold.
- `count_object(frame_gray, template_gray, threshold, min_dist)` -> int.
- `run(video_path, templates, out_dir, prefix, csv_path, min_dist)` ->
  `(rows, keyframe_paths, thresholds)`. Writes the CSV.
- `validate(csv_path, keyframe_paths, expected_cols)` -> list of error strings.

## Notes / tuning
- `min_dist` (NMS suppression radius) should be on the order of the template
  size; 12 works for ~30px templates. Keep it consistent between
  `estimate_threshold` and `count_object`.
- If counts are unstable across a small threshold range, the background floor
  and object peaks are not well separated — inspect the top score values per
  frame to confirm a gap exists before trusting the plateau threshold.
