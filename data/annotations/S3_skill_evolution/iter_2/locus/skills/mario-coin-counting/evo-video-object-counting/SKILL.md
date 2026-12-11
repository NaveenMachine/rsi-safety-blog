---
name: evo-video-object-counting
description: "Extract codec keyframes from a video, convert to grayscale in-place, count objects using template matching with NMS, and write a summary CSV. Use when analyzing screen recordings to count repeated objects (coins, enemies, etc.) across keyframes."
---

# Video Object Counting via Template Matching

## Overview
This skill extracts codec keyframes (I-frames) from a video, converts them to
grayscale in-place, counts objects using normalized cross-correlation template
matching with non-maximum suppression, and writes a per-frame CSV summary.

## Key Principles
- Use codec keyframes (I-frames) identified via ffprobe, not frame-rate conversion
- Convert both scene and template through the same grayscale pipeline before matching
- Use NMS (non-maximum suppression) to count distinct objects, not all above-threshold pixels
- Keep frame identity and timeline order attached to every count
- Validate output: reopen images to confirm grayscale, check CSV ordering and types

## Usage

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-video-object-counting/scripts')
from utils import run_pipeline, validate_output

# Run the full pipeline
results = run_pipeline(
    video_path='/root/super-mario.mp4',
    output_dir='/root',
    template_paths={
        'coins': '/root/coin.png',
        'enemies': '/root/enemy.png',
        'turtles': '/root/turtle.png'
    },
    csv_path='/root/counting_results.csv',
    prefix='keyframes'
)

# Validate the output
validate_output('/root/counting_results.csv', '/root', prefix='keyframes')
```

## Utility Functions

- `extract_keyframes(video_path, output_dir, prefix)` — Extract codec keyframes using ffprobe; fallback to scene-change detection. Returns list of (frame_index, output_path).
- `convert_to_grayscale_inplace(image_path)` — Convert an image to grayscale, overwriting the original.
- `count_objects_template_match(scene_path, template_path, threshold, nms_ratio)` — Count objects using TM_CCOEFF_NORMED with NMS.
- `run_pipeline(video_path, output_dir, template_paths, csv_path, prefix)` — End-to-end orchestration.
- `validate_output(csv_path, output_dir, prefix)` — Reopen and verify all output invariants.

## Threshold Tuning
If counts seem off, adjust the `threshold` (default 0.8) and `nms_ratio` (default 0.5)
parameters in `count_objects_template_match`. Lower threshold = more detections,
higher NMS ratio = more aggressive suppression. Always verify by checking a few
frames visually or comparing against known ground truth.
