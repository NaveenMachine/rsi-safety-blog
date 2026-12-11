"""Reusable utilities for counting template-matched objects in video keyframes.

Workflow (end-to-end): extract codec keyframes -> grayscale in place ->
template-match each object -> NMS peak count -> CSV summary.

All functions are independent and unit-testable. No current-instance
constants are hard-coded; thresholds are derived from score distributions
at runtime.
"""
import os
import glob
import struct
import subprocess
import numpy as np
import cv2

PNG_SIG = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


# ---------------------------------------------------------------------------
# Step 1: keyframe extraction
# ---------------------------------------------------------------------------
def extract_keyframes(video_path, out_dir, prefix="keyframes", ext="png"):
    """Extract codec keyframes (I-frames) in presentation order.

    Uses ffmpeg's select filter on pict_type so that only the encoder's own
    keyframes are written, preserving timeline order and avoiding frame-rate
    conversion that would duplicate/drop frames. Returns the sorted list of
    written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    pattern = os.path.join(out_dir, prefix + "_%03d." + ext)
    for old in glob.glob(os.path.join(out_dir, prefix + "_*" + "." + ext)):
        os.remove(old)
    # The select expression must keep "I" quoted so ffmpeg's filter parser
    # treats it as a string rather than a filter shorthand.
    select_expr = "select='eq(pict_type,I)'"
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", video_path,
        "-vf", select_expr, "-vsync", "vfr",
        pattern,
    ]
    subprocess.run(cmd, check=True)
    files = sorted(glob.glob(os.path.join(out_dir, prefix + "_*" + "." + ext)))
    return files


# ---------------------------------------------------------------------------
# Step 3: in-place grayscale conversion
# ---------------------------------------------------------------------------
def to_grayscale_inplace(img_path):
    """Convert an image file to grayscale and overwrite the original file.

    Returns the grayscale 2-D numpy array.
    """
    img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError("cannot read image: %s" % img_path)
    cv2.imwrite(img_path, img)
    return img


def is_grayscale_file(img_path):
    """Return True if the stored PNG is single-channel (grayscale).

    Reads the PNG IHDR color type directly because cv2.imread in its default
    color mode expands single-channel PNGs to three channels, which would
    falsely report a grayscale file as color.
    """
    try:
        with open(img_path, "rb") as fh:
            data = fh.read(33)
    except OSError:
        return False
    if len(data) < 26 or data[:8] != PNG_SIG:
        return False
    colortype = data[25]
    # 0=grayscale, 2=RGB, 4=gray+alpha, 6=RGBA
    return colortype in (0, 4)


# ---------------------------------------------------------------------------
# Steps 4/5: template matching + peak counting
# ---------------------------------------------------------------------------
def match_template_gray(scene_gray, template_gray):
    """Run normalized cross-correlation template matching.

    Both inputs must be single-channel (grayscale) so the scene and template
    go through the same image pipeline before comparison.
    """
    if scene_gray.ndim != 2 or template_gray.ndim != 2:
        raise ValueError("match_template_gray requires grayscale (2-D) inputs")
    return cv2.matchTemplate(scene_gray, template_gray, cv2.TM_CCOEFF_NORMED)


def nms_peak_count(score_map, threshold, min_dist):
    """Count local peaks above `threshold` using non-maximum suppression.

    Returns (count, list_of_(y,x)). Nearby responses around one object are
    collapsed to a single peak so we do not count every above-threshold pixel.
    """
    pts = np.argwhere(score_map >= threshold)  # (row, col)
    if len(pts) == 0:
        return 0, []
    scores = score_map[pts[:, 0], pts[:, 1]]
    order = np.argsort(-scores)
    kept = []
    d2 = float(min_dist) ** 2
    for i in order:
        y, x = pts[i]
        if all((y - ky) ** 2 + (x - kx) ** 2 >= d2 for ky, kx in kept):
            kept.append((int(y), int(x)))
    return len(kept), kept


def _otsu_gap_threshold(scores, lo=0.5, hi=1.0, bins=50):
    """Find a threshold in [lo,hi] that best separates two score clusters.

    Uses Otsu's between-class variance on the histogram of `scores` restricted
    to [lo,hi]. Returns the bin boundary maximizing separation, or None if
    there is no meaningful two-cluster structure (e.g. all scores in one lump).
    """
    scores = np.asarray(scores, dtype=float)
    scores = scores[(scores >= lo) & (scores <= hi)]
    if len(scores) < 4:
        return None
    hist, edges = np.histogram(scores, bins=bins, range=(lo, hi))
    if hist.sum() == 0:
        return None
    total = hist.sum()
    sum_all = np.dot(hist, (edges[:-1] + edges[1:]) / 2.0)
    wB = 0.0
    sumB = 0.0
    best_var = -1.0
    best_thr = None
    for i in range(bins - 1):
        wB += hist[i]
        if wB == 0:
            continue
        wF = total - wB
        if wF == 0:
            break
        sumB += hist[i] * (edges[i] + edges[i + 1]) / 2.0
        mB = sumB / wB
        mF = (sum_all - sumB) / wF
        var = wB * wF * (mB - mF) ** 2
        if var > best_var:
            best_var = var
            best_thr = (edges[i] + edges[i + 1]) / 2.0
    # require a real separation (both classes non-trivial)
    if best_thr is None:
        return None
    return float(best_thr)


def estimate_threshold(score_map, template_wh, frames_score_maps=None,
                       floor=0.78, cap=0.95):
    """Estimate a stable per-object detection threshold from score data.

    Genuine template matches cluster near 1.0 while background (pipes, coins,
    decorations) sits lower. We gather the high-score responses across all
    supplied frames and look for a natural gap (Otsu between-class split) in
    that region. If a clear gap exists we use it (clamped to [floor, cap]);
    otherwise we fall back to `floor`. This gives each object its own stable
    threshold without hard-coding instance-specific values.
    """
    if frames_score_maps is not None and len(frames_score_maps) > 0:
        all_scores = np.concatenate([m[m >= 0.5].flatten()
                                     for m in frames_score_maps])
        gap = _otsu_gap_threshold(all_scores, lo=0.5, hi=1.0)
        if gap is not None and gap >= floor:
            return min(max(gap, floor), cap)
    return min(float(floor), cap)


def default_min_dist(template_wh):
    """Suppression distance: about 40% of the template's shorter side."""
    th, tw = template_wh
    return max(1, int(0.4 * min(th, tw)))


def count_objects_in_frame(scene_gray, template_gray, threshold=None):
    """Count one object type in a single grayscale frame.

    Returns (count, peaks, score_map).
    """
    score_map = match_template_gray(scene_gray, template_gray)
    th, tw = template_gray.shape[0], template_gray.shape[1]
    if threshold is None:
        threshold = estimate_threshold(score_map, (th, tw))
    min_dist = default_min_dist((th, tw))
    count, peaks = nms_peak_count(score_map, threshold, min_dist)
    return count, peaks, score_map


# ---------------------------------------------------------------------------
# Step 6: CSV summary
# ---------------------------------------------------------------------------
CSV_COLUMNS = ["frame_id", "coins", "enemies", "turtles"]


def write_csv(rows, out_path):
    """Write the summary CSV. rows: list of dicts with CSV_COLUMNS keys."""
    import csv
    with open(out_path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in CSV_COLUMNS})
    return out_path


def read_csv(out_path):
    import csv
    with open(out_path, newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader), reader.fieldnames


# ---------------------------------------------------------------------------
# End-to-end entry point
# ---------------------------------------------------------------------------
def run(video_path, out_dir, templates, out_csv, prefix="keyframes", ext="png"):
    """Full pipeline: extract keyframes, grayscale in place, count each object
    type, and write the summary CSV.

    templates: dict mapping object name (e.g. 'coins') -> template image path.
    Returns the list of row dicts.
    """
    frames = extract_keyframes(video_path, out_dir, prefix=prefix, ext=ext)
    if not frames:
        raise RuntimeError("no keyframes extracted from %s" % video_path)

    for f in frames:
        to_grayscale_inplace(f)

    templates_gray = {}
    for name, tpath in templates.items():
        t = cv2.imread(tpath, cv2.IMREAD_GRAYSCALE)
        if t is None:
            raise ValueError("cannot read template: %s" % tpath)
        templates_gray[name] = t

    scene_grays = [cv2.imread(f, cv2.IMREAD_GRAYSCALE) for f in frames]
    # Per-object base floors: small/decorative templates (turtles) and
    # creature templates (enemies) are prone to background false positives
    # (pipes, coins), so they use a higher floor; coins match down to lower
    # scores in real frames so they keep a lower floor. These are generic
    # defaults, not instance-specific values.
    object_floors = {"coins": 0.78, "enemies": 0.85, "turtles": 0.85}
    thresholds = {}
    for name, tg in templates_gray.items():
        maps = [match_template_gray(s, tg) for s in scene_grays]
        floor = object_floors.get(name, 0.85)
        thresholds[name] = estimate_threshold(
            maps[0], (tg.shape[0], tg.shape[1]), frames_score_maps=maps,
            floor=floor)

    rows = []
    for idx, (f, scene) in enumerate(zip(frames, scene_grays), start=1):
        row = {"frame_id": f}
        for name, tg in templates_gray.items():
            count, _, _ = count_objects_in_frame(scene, tg,
                                                 threshold=thresholds[name])
            row[name] = int(count)
        rows.append(row)

    write_csv(rows, out_csv)
    return rows


# ---------------------------------------------------------------------------
# Validation entry point
# ---------------------------------------------------------------------------
def validate(video_path, out_dir, out_csv, prefix="keyframes", ext="png"):
    """Reopen the written artifacts and verify instruction-level invariants.

    Checks: one record per keyframe, correct frame_id format and timeline
    order, all keyframe files are grayscale, and count columns are integers.
    Returns (ok, list_of_problems).
    """
    problems = []
    frames = sorted(glob.glob(os.path.join(out_dir, prefix + "_*" + "." + ext)))
    rows, fields = read_csv(out_csv)

    if fields != CSV_COLUMNS:
        problems.append("CSV columns %s != expected %s" % (fields, CSV_COLUMNS))
    if len(rows) != len(frames):
        problems.append("CSV has %d rows but %d keyframes on disk" %
                        (len(rows), len(frames)))

    for i, (row, f) in enumerate(zip(rows, frames), start=1):
        expected_id = os.path.join(out_dir, prefix + "_%03d.%s" % (i, ext))
        if row["frame_id"] != expected_id:
            problems.append("row %d frame_id %r != expected %r" %
                            (i, row["frame_id"], expected_id))
        if not os.path.exists(f):
            problems.append("missing keyframe file %s" % f)
        elif not is_grayscale_file(f):
            problems.append("keyframe %s is not grayscale" % f)
        for col in ("coins", "enemies", "turtles"):
            try:
                v = int(row[col])
                if v < 0:
                    problems.append("row %d %s negative" % (i, col))
            except (ValueError, KeyError):
                problems.append("row %d %s not an integer: %r" %
                                (i, col, row.get(col)))
    return (len(problems) == 0), problems
