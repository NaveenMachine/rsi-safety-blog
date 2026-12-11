"""Utility functions for counting game objects (coins/enemies/turtles) in
Super Mario screen-recording keyframes via template matching.

Design principles (from public video-object-counting principles):
  * Use codec key frames (I-frames) in presentation order.
  * Convert scene and template through the SAME grayscale pipeline.
  * Count LOCAL PEAKS with non-maximum suppression, not above-threshold pixels.
  * Choose the detection threshold from a data-driven stable plateau so small
    parameter changes do not flip the counts (separates true object peaks from
    the persistent background response floor).
  * Keep frame identity + timeline order attached to every count.
"""
import os
import csv
import subprocess
import numpy as np
import cv2

# Required CSV column order per the task contract.
CSV_COLUMNS = ["frame_id", "coins", "enemies", "turtles"]


def find_codec_keyframe_indices(video_path):
    """Return sorted list of codec I-frame (key frame) indices in timeline order.

    Uses ffmpeg showinfo which reports 'iskey:1' / 'type:I' per decoded frame.
    Falls back to ffprobe pict_type if showinfo is unavailable.
    """
    log = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", video_path, "-map", "0:v:0",
         "-vf", "showinfo", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stdout
    indices = []
    for line in log.splitlines():
        if "iskey:1" in line or "type:I" in line:
            parts = line.split()
            for i, p in enumerate(parts):
                if p == "n:" and i + 1 < len(parts):
                    try:
                        indices.append(int(parts[i + 1]))
                    except ValueError:
                        pass
                    break
    if not indices:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "frame=pict_type", "-of", "csv", video_path],
            capture_output=True, text=True,
        ).stdout
        idx = 0
        for line in out.splitlines():
            if line.strip().endswith("I"):
                indices.append(idx)
            idx += 1
    return sorted(set(indices))


def extract_keyframes(video_path, indices, out_dir, prefix="keyframes"):
    """Extract the given frame indices from the video as PNG files.

    Returns list of (frame_index, filepath) in timeline order. Files are named
    {prefix}_{nnn}.png where nnn is the 1-based position in timeline order.
    """
    os.makedirs(out_dir, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    results = []
    for pos, idx in enumerate(indices, start=1):
        idx = max(0, min(idx, total - 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            for _ in range(idx):
                ok, fr = cap.read()
        path = os.path.join(out_dir, "%s_%03d.png" % (prefix, pos))
        if ok:
            cv2.imwrite(path, fr)
            results.append((idx, path))
    cap.release()
    return results


def to_grayscale_inplace(path):
    """Convert an RGB image to grayscale and overwrite the original file."""
    img = cv2.imread(path)
    if img is None:
        raise FileNotFoundError(path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    cv2.imwrite(path, gray)
    return gray


def load_template_gray(path):
    """Load a template image and convert to grayscale (same pipeline as frames)."""
    img = cv2.imread(path)
    if img is None:
        raise FileNotFoundError(path)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def match_scores(frame_gray, template_gray):
    """Normalized cross-correlation score map between frame and template."""
    return cv2.matchTemplate(frame_gray, template_gray, cv2.TM_CCOEFF_NORMED)


def nms_peaks(score_map, threshold, min_dist):
    """Iteratively extract local peaks above threshold with NMS suppression.

    Returns list of (y, x, score) sorted by descending score.
    """
    res = score_map.copy().astype(np.float64)
    peaks = []
    while True:
        loc = np.unravel_index(np.argmax(res), res.shape)
        val = res[loc]
        if val < threshold:
            break
        peaks.append((int(loc[0]), int(loc[1]), float(val)))
        y, x = loc
        res[max(0, y - min_dist):min(res.shape[0], y + min_dist + 1),
            max(0, x - min_dist):min(res.shape[1], x + min_dist + 1)] = -1.0
    return peaks


def estimate_threshold(score_maps, lo=0.5, hi=0.99, step=0.01, min_dist=12):
    """Pick a threshold separating true object peaks from the background floor.

    True object peaks (clean template matches) register at high normalized
    cross-correlation scores (typically >= ~0.85), while the persistent
    background response floor stays lower. We pool the score maps, sort the
    candidate scores (>= 0.6) descending, and find the largest single drop
    (gap) in the top of that distribution: the gap between the sparse object
    cluster and the dense background floor. The threshold is placed at the
    midpoint of that gap, clamped to the stable high-confidence band [0.82, 0.92]
    where counts are insensitive to small changes. This is data-driven (uses the
    current frames/templates) and robust.
    """
    pooled = np.concatenate([sm.flatten() for sm in score_maps])
    cand = np.sort(pooled[pooled >= 0.6])[::-1]
    if cand.size < 2:
        return 0.88
    topk = min(cand.size - 1, 100)
    seg = cand[:topk + 1]
    drops = np.diff(seg)  # negative
    idx = int(np.argmin(drops))
    gap_high = float(seg[idx])
    gap_low = float(seg[idx + 1])
    thr = (gap_high + gap_low) / 2.0
    # clamp to the stable high-confidence band
    thr = max(0.82, min(0.92, thr))
    return float(thr)


def count_object(frame_gray, template_gray, threshold, min_dist=12):
    """Count occurrences of a template in a frame using NMS peak counting."""
    sm = match_scores(frame_gray, template_gray)
    return len(nms_peaks(sm, threshold, min_dist))


def run(video_path, templates, out_dir="/root", prefix="keyframes",
        csv_path="/root/counting_results.csv", min_dist=12):
    """End-to-end pipeline.

    templates: dict name -> template image path, e.g.
        {'coins': '/root/coin.png', 'enemies': '/root/enemy.png',
         'turtles': '/root/turtle.png'}
    Returns (rows, keyframe_paths, thresholds).
    """
    indices = find_codec_keyframe_indices(video_path)
    kf = extract_keyframes(video_path, indices, out_dir, prefix=prefix)
    for _idx, path in kf:
        to_grayscale_inplace(path)
    tgray = {name: load_template_gray(p) for name, p in templates.items()}
    frames = {path: cv2.imread(path, cv2.IMREAD_GRAYSCALE) for _idx, path in kf}
    score_maps = {name: [match_scores(fr, tg) for _idx, fr in frames.items()]
                  for name, tg in tgray.items()}
    thresholds = {name: estimate_threshold(sms, min_dist=min_dist)
                  for name, sms in score_maps.items()}
    rows = []
    for _idx, path in kf:
        fr = frames[path]
        row = {"frame_id": path}
        for name, tg in tgray.items():
            row[name] = count_object(fr, tg, thresholds[name], min_dist=min_dist)
        rows.append(row)
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLUMNS)
        for r in rows:
            w.writerow([r[c] for c in CSV_COLUMNS])
    return rows, [p for _i, p in kf], thresholds


def validate(csv_path, keyframe_paths, expected_cols=None):
    """Reopen deliverables and check instruction-level invariants."""
    if expected_cols is None:
        expected_cols = CSV_COLUMNS
    errs = []
    if not os.path.exists(csv_path):
        return ["missing csv: %s" % csv_path]
    with open(csv_path) as f:
        rd = list(csv.reader(f))
    if not rd:
        return ["empty csv"]
    if rd[0] != expected_cols:
        errs.append("header mismatch: %s vs %s" % (rd[0], expected_cols))
    body = rd[1:]
    if len(body) != len(keyframe_paths):
        errs.append("row count %d != keyframes %d" % (len(body), len(keyframe_paths)))
    for i, (row, kp) in enumerate(zip(body, keyframe_paths)):
        if row[0] != kp:
            errs.append("row %d frame_id %s != %s" % (i, row[0], kp))
        if not os.path.exists(kp):
            errs.append("missing keyframe %s" % kp)
        else:
            im = cv2.imread(kp, cv2.IMREAD_UNCHANGED)
            if im is None or im.ndim != 2:
                errs.append("keyframe %s not grayscale" % kp)
        for c in row[1:]:
            try:
                if int(c) < 0:
                    errs.append("negative count in row %d" % i)
            except ValueError:
                errs.append("non-integer count %r in row %d" % (c, i))
    return errs
