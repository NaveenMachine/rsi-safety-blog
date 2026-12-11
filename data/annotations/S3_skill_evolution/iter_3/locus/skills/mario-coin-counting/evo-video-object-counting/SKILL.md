---
name: evo-video-object-counting
description: "Extract codec keyframes from a video, convert to grayscale in-place, count objects (coins, enemies, turtles) via template matching with NMS, and write a summary CSV. Use when the task involves video frame extraction, template-based object detection/counting, or generating per-frame counting results from screen recordings."
---

# Video Object Counting with Templates

Extract codec keyframes from a video, convert them to grayscale in-place, count
objects using grayscale template matching with non-maximum suppression, and
write a per-frame CSV summary.

## Workflow

1. **Discover codec keyframes** — Use `ffprobe` to list I-frame timestamps in
   presentation order. These are the "key frames" to extract.
2. **Extract keyframes** — Use `ffmpeg` to grab one frame at each keyframe
   timestamp. Name them `keyframes_001.png`, `keyframes_002.png`, … in
   timeline order.
3. **Convert to grayscale in-place** — Open each extracted PNG, convert RGB →
   grayscale, and overwrite the original file.
4. **Template matching** — For each object type, load the template as
   grayscale, run `cv2.matchTemplate` with `TM_CCOEFF_NORMED`, and count
   local peaks above a threshold using NMS so each object is counted once.
5. **Write CSV** — Columns: `frame_id`, `coins`, `enemies`, `turtles`.
   `frame_id` is the full path `/root/keyframes_%03d.png`.
6. **Validate** — Reopen the CSV and images to confirm column names, row
   count, grayscale colorspace (PNG color type 0), and non-negative integer
   counts.

## Key Principles

- Preserve presentation order of keyframes; do not apply frame-rate conversion.
- Convert both scene and template through the same grayscale pipeline before
  matching.
- The score map has clusters of nearby responses around one object; count
  local peaks (NMS), not every above-threshold pixel.
- NMS distance should be roughly half the smaller template dimension.

## Threshold Selection

Thresholds are object-specific and must be estimated from the score
distribution. For each object type:

1. Run template matching on all frames.
2. Identify the score range of true detections (high peaks at varying
   positions) vs. background noise (consistent peaks at fixed positions or
   low scores).
3. Set the threshold between the background max and the true detection min.

General guidance:
- If background peaks are consistent across frames at the same position with
  score S_bg, and true detections have score S_true > S_bg, set threshold
  between S_bg and S_true.
- If no clear background interference, a threshold of 0.75–0.85 works well.
- For small templates (< 30px), background matching can be stronger; use
  higher thresholds (0.85–0.90).

## Grayscale Validation

To check if a PNG is truly grayscale, read the IHDR chunk:
- Offset 25 in the file header contains the color type byte.
- Color type 0 = grayscale, 2 = RGB, 6 = RGBA.
- `cv2.imread()` with default flags always returns 3 channels regardless of
  the file's actual color type, so use the PNG header check instead.

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-video-object-counting/scripts')
from utils import (
    get_keyframe_times, extract_keyframes,
    convert_to_grayscale_inplace, count_objects,
    write_results_csv, validate_output, is_grayscale_png
)
import cv2

# Step 1: Extract keyframes
times = get_keyframe_times('/root/super-mario.mp4')
frame_paths = extract_keyframes('/root/super-mario.mp4', '/root', times)

# Step 2: Load templates (grayscale)
templates = {}
for name in ['coin', 'enemy', 'turtle']:
    templates[name] = cv2.imread(f'/root/{name}.png', cv2.IMREAD_GRAYSCALE)

# Step 3: Convert frames to grayscale in-place
for fp in frame_paths:
    convert_to_grayscale_inplace(fp)

# Step 4-5: Count objects with per-object thresholds
# Thresholds should be estimated from score distribution analysis
thresholds = {'coin': 0.75, 'enemy': 0.8, 'turtle': 0.88}

results = []
for i, fp in enumerate(frame_paths, 1):
    frame = cv2.imread(fp, cv2.IMREAD_GRAYSCALE)
    counts = {}
    for name in ['coin', 'enemy', 'turtle']:
        counts[name] = count_objects(frame, templates[name], threshold=thresholds[name])
    results.append({
        'frame_id': fp,
        'coins': counts['coin'],
        'enemies': counts['enemy'],
        'turtles': counts['turtle']
    })

# Step 6: Write CSV and validate
write_results_csv(results, '/root/counting_results.csv')
errors = validate_output('/root/counting_results.csv', frame_paths)
if errors:
    print("Fix:", errors)
else:
    print("Validation passed")
```

## Threshold Tuning

If counts look wrong, analyze the score distribution:

```python
import cv2, numpy as np
tmpl = cv2.imread('template.png', cv2.IMREAD_GRAYSCALE)
frame = cv2.imread('frame.png', cv2.IMREAD_GRAYSCALE)
result = cv2.matchTemplate(frame, tmpl, cv2.TM_CCOEFF_NORMED)
print(f"max={result.max():.4f}, 95th={np.percentile(result,95):.4f}")
# Check peaks at various thresholds
for t in [0.6, 0.7, 0.75, 0.8, 0.85, 0.9]:
    print(f"  threshold {t}: {np.sum(result >= t)} pixels")
```

Check stability: counts should not change dramatically for small threshold
changes (±0.05). If they do, the threshold is in an unstable region.
