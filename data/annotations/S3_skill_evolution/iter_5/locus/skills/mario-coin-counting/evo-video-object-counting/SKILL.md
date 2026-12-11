---
name: evo-video-object-counting
description: "Count template-matched objects (coins/enemies/turtles) in video codec keyframes and write a per-frame CSV. Use when a task asks to extract keyframes from a video, grayscale them in place, detect objects via template matching, and summarize counts per frame."
---

# Video Object Counting with Templates

Count how many instances of several object types appear in each codec
keyframe of a screen-recording video, and write a per-frame CSV.

## When to use

- A task gives a video (e.g. a game recording) plus small template images for
  one or more object types and asks for a per-frame count CSV.
- Steps map to: (1) extract codec keyframes, (2) grayscale frames in place,
  (3) template-match each object, (4) count peaks with NMS, (5) write CSV.

## Key principles (from public domain knowledge)

- **Keyframes = codec I-frames.** Extract with ffmpeg's `select` filter on
  `pict_type`, preserving presentation order and avoiding frame-rate
  conversion that duplicates/drops frames. Confirm the count from the files
  actually written.
- **Same image pipeline.** Convert scene AND template to grayscale before
  `matchTemplate` (normalized cross-correlation).
- **Count peaks, not pixels.** A score map has clusters of nearby responses
  around one object; use non-maximum suppression to collapse them into one
  peak per object.
- **No universal threshold.** Genuine matches in a clean recording cluster
  near 1.0 while background stays lower. Anchor the threshold to that gap and
  confirm small parameter changes do not flip the count.
- **Background false positives.** Small or shape-generic templates (e.g. a
  turtle) can match unrelated scene elements (pipes, coins, HUD) at moderate
  scores. Visually confirm candidates: a genuine object matches the template
  shape closely (high score, correct silhouette), while a background match
  only partially resembles it. Use a higher per-object floor for templates
  prone to background interference so only true matches are counted.
- **Validate the artifact.** Reopen written images and the CSV to confirm
  colorspace (grayscale), one record per keyframe, correct `frame_id` format
  and timeline order, and integer count columns.

## End-to-end usage (runnable example)

This block is the complete deliverable procedure. Adapt only the input/output
paths and the template map to the current task's object names and files.

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-video-object-counting/scripts')
import utils

video = '/root/super-mario.mp4'
out_dir = '/root'                      # where keyframes_001.png ... are written
templates = {
    'coins':   '/root/coin.png',
    'enemies': '/root/enemy.png',
    'turtles': '/root/turtle.png',
}
out_csv = '/root/counting_results.csv'

rows = utils.run(video, out_dir, templates, out_csv)
for r in rows:
    print(r)

ok, problems = utils.validate(video, out_dir, out_csv)
print('VALIDATE', ok, problems)
assert ok, problems
```

The CSV has columns `frame_id,coins,enemies,turtles`. `frame_id` is the
absolute keyframe path `/root/keyframes_%03d.png` in timeline order; the other
three columns are per-frame integer counts. The keyframe files are converted
to grayscale IN PLACE (the original RGB files are overwritten).

## Modular functions (scripts/utils.py)

- `extract_keyframes(video_path, out_dir, prefix='keyframes', ext='png')`
  -> sorted list of written keyframe paths (ffmpeg `select='eq(pict_type,I)'`).
- `to_grayscale_inplace(img_path)` -> grayscale array; overwrites the file.
- `is_grayscale_file(img_path)` -> bool (reads PNG IHDR color type; robust to
  cv2's default color expansion).
- `match_template_gray(scene_gray, template_gray)` -> normalized score map.
- `nms_peak_count(score_map, threshold, min_dist)` -> (count, [(y,x),...]).
- `estimate_threshold(score_map, template_wh, frames_score_maps=None,
  floor=0.78, cap=0.95)` -> stable threshold from the score gap. `run()` uses
  per-object floors (coins 0.78, enemies 0.85, turtles 0.85) because small /
  creature templates are more prone to background false positives.
- `default_min_dist(template_wh)` -> suppression distance (~40% of shorter side).
- `count_objects_in_frame(scene_gray, template_gray, threshold=None)`
  -> (count, peaks, score_map).
- `write_csv(rows, out_path)` / `read_csv(out_path)`.
- `run(video_path, out_dir, templates, out_csv, prefix='keyframes', ext='png')`
  -> end-to-end; returns row dicts and writes the CSV.
- `validate(video_path, out_dir, out_csv, prefix='keyframes', ext='png')`
  -> (ok, problems); reopens artifacts and checks invariants.

## Notes / pitfalls

- The ffmpeg `select` value `I` must stay quoted (`select='eq(pict_type,I)'`)
  or ffmpeg treats it as a filter shorthand and errors.
- Read grayscale frames with `cv2.IMREAD_GRAYSCALE`; default `cv2.imread`
  expands single-channel PNGs to 3 channels.
- If a template never reaches the threshold floor in any frame, the threshold
  relaxes toward the global max so the strongest genuine match is still
  captured (avoids silently reporting all zeros for a real object).
