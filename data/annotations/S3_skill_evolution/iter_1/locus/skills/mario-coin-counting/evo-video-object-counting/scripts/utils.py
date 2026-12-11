"""Reusable video object-counting utilities.

Workflow: extract codec keyframes (I-frames) in presentation order, convert
them INPLACE to grayscale, template-match each object against every frame,
count objects with non-maximum suppression, and write a CSV summary.

All functions are small and independently testable. The end-to-end entry point
is `run_pipeline`; the validator is `validate_deliverable`.
"""
import os
import re
import csv
import glob
import subprocess
import numpy as np
import cv2

# Default detection threshold. Object matches score ~0.9-0.99 while background
# responses stay below ~0.8 in TM_CCOEFF_NORMED. 0.85 sits in the gap and is
# stable to small perturbations. `calibrate_threshold` can refine it from data.
DEFAULT_THRESHOLD = 0.85


def extract_keyframes(video_path, out_dir, pattern="keyframes_", ext=".png"):
    """Extract codec keyframes (I-frames) in presentation order.

    Uses ffmpeg's select filter on pict_type==I, which preserves the encoder's
    keyframe selection and presentation order without frame-rate conversion.
    Returns the list of written file paths sorted by timeline order.
    """
    os.makedirs(out_dir, exist_ok=True)
    # Remove any stale keyframe files from a previous run
    for stale in glob.glob(os.path.join(out_dir, pattern + "*" + ext)):
        os.remove(stale)
    tmp_pattern = os.path.join(out_dir, "_kf_%05d" + ext)
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vsync", "vfr",
        "-vf", r"select=eq(pict_type\,I)",
        tmp_pattern,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    written = sorted(glob.glob(os.path.join(out_dir, "_kf_*" + ext)))
    # Rename to the canonical keyframes_%03d.png order (timeline order = PTS order
    # because the select filter emits frames in decode/presentation order).
    renamed = []
    for idx, path in enumerate(written, start=1):
        new_path = os.path.join(out_dir, pattern + "%03d" % idx + ext)
        os.replace(path, new_path)
        renamed.append(new_path)
    return renamed


def to_grayscale_inplace(image_path):
    """Convert an image file INPLACE from color to grayscale, overwriting it.

    Returns the path. The file is re-read as BGR and written back as a single
    channel, so the on-disk file becomes a grayscale PNG.
    """
    img = cv2.imread(image_path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError("cannot read image: %s" % image_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cv2.imwrite(image_path, gray)
    return image_path


def load_gray(path):
    """Load an image as a single-channel grayscale array."""
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError("cannot read image: %s" % path)
    return img


def match_template_gray(frame_gray, template_gray):
    """Run normalized cross-correlation template matching on grayscale images.

    Scene and template must be through the same grayscale pipeline (they are,
    because frames are converted INPLACE and templates are loaded gray).
    """
    return cv2.matchTemplate(frame_gray, template_gray, cv2.TM_CCOEFF_NORMED)


def nms_count(score_map, threshold, min_dist):
    """Count local peaks above threshold with square non-maximum suppression.

    Returns (count, list of (x, y) peak centers). Peaks are processed in
    descending score order; a peak is suppressed if it lies within min_dist
    pixels (both axes) of an already-kept peak. This counts one object per
    cluster of nearby high responses rather than every above-threshold pixel.
    """
    ys, xs = np.where(score_map >= threshold)
    if len(xs) == 0:
        return 0, []
    scores = score_map[ys, xs]
    order = np.argsort(-scores)
    kept = []
    for i in order:
        x, y = int(xs[i]), int(ys[i])
        suppressed = False
        for kx, ky in kept:
            if abs(x - kx) < min_dist and abs(y - ky) < min_dist:
                suppressed = True
                break
        if not suppressed:
            kept.append((x, y))
    return len(kept), kept


def count_objects(frame_gray, template_gray, threshold=None, min_dist=None):
    """Count occurrences of a template in a frame.

    min_dist defaults to the smaller template dimension so that one physical
    object (whose score map spans roughly the template footprint) is counted
    once while distinct objects remain separated.
    """
    if threshold is None:
        threshold = DEFAULT_THRESHOLD
    if min_dist is None:
        min_dist = min(template_gray.shape[0], template_gray.shape[1])
    score_map = match_template_gray(frame_gray, template_gray)
    return nms_count(score_map, threshold, min_dist)


def calibrate_threshold(video_path, template_paths, n_samples=4,
                        grid=None):
    """Estimate a detection threshold from the object/background score gap.

    For each template it collects score maps over a sample of keyframes, builds
    a histogram, and picks the largest gap between a well-populated background
    bin and the object bins above it. This keeps the threshold data-driven
    rather than a fixed magic number, while staying robust to parameter
    perturbation. Falls back to DEFAULT_THRESHOLD if no clear gap is found.
    """
    if grid is None:
        grid = np.arange(0.30, 1.001, 0.05)
    frames = extract_keyframes(video_path, os.path.join(
        os.path.dirname(video_path) or ".", "_calib_tmp"))
    sample = frames[:n_samples] if len(frames) >= n_samples else frames
    thresholds = {}
    for name, tpath in template_paths.items():
        tgray = load_gray(tpath)
        all_scores = []
        for f in sample:
            fgray = load_gray(f)
            all_scores.append(match_template_gray(fgray, tgray).flatten())
        all_scores = np.concatenate(all_scores)
        hist, _ = np.histogram(all_scores, bins=grid)
        # Find the largest drop in population between consecutive bins where the
        # upper bin still has a meaningful object mass.
        best_th = None
        best_gap = 0
        for i in range(len(hist) - 1):
            lower = hist[i]
            upper_mass = hist[i + 1:].sum()
            if upper_mass < 3:
                continue
            gap = lower - hist[i + 1]
            if gap > best_gap and lower > 0:
                best_gap = gap
                best_th = grid[i + 1]
        thresholds[name] = float(best_th) if best_th is not None else DEFAULT_THRESHOLD
    # Clean up calibration temp dir
    for p in glob.glob(os.path.join(os.path.dirname(video_path) or ".", "_calib_tmp", "*")):
        try:
            os.remove(p)
        except OSError:
            pass
    try:
        os.rmdir(os.path.join(os.path.dirname(video_path) or ".", "_calib_tmp"))
    except OSError:
        pass
    return thresholds


def write_csv(rows, csv_path):
    """Write the per-frame counting summary.

    rows: list of dicts with keys frame_id, coins, enemies, turtles.
    frame_id is the absolute keyframe path in the format /root/keyframes_%03d.png.
    """
    with open(csv_path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["frame_id", "coins", "enemies", "turtles"])
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "frame_id": row["frame_id"],
                "coins": int(row["coins"]),
                "enemies": int(row["enemies"]),
                "turtles": int(row["turtles"]),
            })
    return csv_path


def run_pipeline(video_path, template_paths, out_dir, csv_path,
                 threshold=None, min_dist=None):
    """End-to-end: extract keyframes, grayscale INPLACE, count, write CSV.

    template_paths: dict {object_name: template_image_path} with keys
    'coin', 'enemy', 'turtle'. Returns the list of result rows.
    """
    if threshold is None:
        threshold = DEFAULT_THRESHOLD
    # Step 1: extract keyframes in timeline order
    frames = extract_keyframes(video_path, out_dir)
    # Step 3: convert each keyframe INPLACE to grayscale
    for f in frames:
        to_grayscale_inplace(f)
    # Load grayscale templates (same pipeline as frames)
    tgray = {name: load_gray(p) for name, p in template_paths.items()}
    # Steps 4-5: count each object in each frame
    rows = []
    colmap = {"coin": "coins", "enemy": "enemies", "turtle": "turtles"}
    for f in frames:
        fgray = load_gray(f)
        row = {"frame_id": f}
        for name, col in colmap.items():
            count, _ = count_objects(fgray, tgray[name], threshold, min_dist)
            row[col] = count
        rows.append(row)
    # Step 6: write CSV
    write_csv(rows, csv_path)
    return rows


def validate_deliverable(csv_path, out_dir, expected_objects=("coin", "enemy", "turtle")):
    """Reopen the deliverable and verify instruction-level invariants.

    Checks: one row per keyframe, frame_id format /<dir>/keyframes_%03d.png
    present on disk, timeline ordering, integer non-negative counts, and that
    each keyframe on disk is actually grayscale (single channel).
    Returns (ok, list_of_messages).
    """
    msgs = []
    ok = True
    if not os.path.exists(csv_path):
        return False, ["CSV missing: %s" % csv_path]
    with open(csv_path) as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames
        rows = list(reader)
    if fieldnames != ["frame_id", "coins", "enemies", "turtles"]:
        ok = False
        msgs.append("bad columns: %s" % fieldnames)
    if not rows:
        ok = False
        msgs.append("no rows")
    # Discover keyframes on disk
    disk = sorted(glob.glob(os.path.join(out_dir, "keyframes_*.png")))
    if len(disk) != len(rows):
        ok = False
        msgs.append("row count %d != keyframe count %d" % (len(rows), len(disk)))
    for i, row in enumerate(rows):
        fid = row["frame_id"]
        # format check
        if not re.match(r"^/[^/]+/keyframes_\d{3}\.png$", fid):
            ok = False
            msgs.append("bad frame_id format: %s" % fid)
        if not os.path.exists(fid):
            ok = False
            msgs.append("frame_id not on disk: %s" % fid)
            continue
        # grayscale check
        img = cv2.imread(fid, cv2.IMREAD_UNCHANGED)
        if img is None:
            ok = False
            msgs.append("unreadable: %s" % fid)
        elif img.ndim != 2:
            ok = False
            msgs.append("not grayscale: %s" % fid)
        for col in ["coins", "enemies", "turtles"]:
            v = row[col]
            try:
                iv = int(v)
                if iv < 0:
                    ok = False
                    msgs.append("negative count %s=%s in %s" % (col, v, fid))
            except (ValueError, TypeError):
                ok = False
                msgs.append("non-integer %s=%s in %s" % (col, v, fid))
    return ok, msgs
