import cv2
import numpy as np
import subprocess
import os
import re


def get_keyframe_times(video_path):
    """Extract codec keyframe (I-frame) timestamps from video in presentation order."""
    cmd = [
        'ffprobe', '-v', 'error', '-select_streams', 'v',
        '-show_entries', 'frame=pts_time,pict_type',
        '-of', 'csv=p=0', video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    times = []
    for line in result.stdout.strip().split('\n'):
        if not line.strip():
            continue
        parts = line.split(',')
        if len(parts) >= 2 and parts[1] == 'I':
            times.append(float(parts[0]))
    return sorted(times)


def extract_keyframes(video_path, output_dir, times=None):
    """Extract keyframes from video at specified times (or all codec keyframes).
    Returns list of output file paths in timeline order.
    """
    if times is None:
        times = get_keyframe_times(video_path)
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for i, t in enumerate(times, 1):
        out_path = os.path.join(output_dir, f'keyframes_{i:03d}.png')
        cmd = ['ffmpeg', '-y', '-ss', f'{t:.6f}', '-i', video_path,
               '-frames:v', '1', '-q:v', '2', out_path]
        subprocess.run(cmd, capture_output=True)
        if os.path.exists(out_path):
            paths.append(out_path)
    return paths


def convert_to_grayscale_inplace(image_path):
    """Convert an image to grayscale in-place (overwrite the original file)."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Cannot read image: {image_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cv2.imwrite(image_path, gray)
    return gray


def ensure_grayscale(image_path):
    """Ensure image is grayscale, converting in-place if needed."""
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"Cannot read image: {image_path}")
    # Check if file is actually grayscale or color
    img_full = cv2.imread(image_path)
    if img_full is not None and len(img_full.shape) == 3:
        cv2.imwrite(image_path, img)
    return img


def count_objects(frame_gray, template_gray, threshold=0.8, nms_distance=None):
    """Count objects in a grayscale frame using template matching with NMS.
    
    Uses adaptive thresholding: if the max score is high (>0.9), it indicates
    true object presence and we use a higher threshold to avoid background noise.
    If the max score is moderate, we use the provided threshold.
    
    Args:
        frame_gray: Grayscale frame (2D numpy array)
        template_gray: Grayscale template (2D numpy array)
        threshold: Base match threshold (0-1). Used when no strong peaks exist.
        nms_distance: Minimum distance between peaks (pixels). Defaults to half the smaller template dimension.
    
    Returns:
        Number of detected objects
    """
    th, tw = template_gray.shape[:2]
    fh, fw = frame_gray.shape[:2]
    if th > fh or tw > fw:
        return 0
    
    if nms_distance is None:
        nms_distance = max(1, min(th, tw) // 2)
    
    result = cv2.matchTemplate(frame_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    max_score = float(result.max())
    
    # Adaptive threshold: if strong peaks exist, use a higher threshold
    # to separate true detections from background noise
    if max_score > 0.9:
        effective_threshold = max(threshold, 0.85)
    else:
        effective_threshold = threshold
    
    # Find peaks above effective threshold
    locations = np.where(result >= effective_threshold)
    if len(locations[0]) == 0:
        return 0
    
    # Build list of (score, y, x)
    points = []
    for y, x in zip(*locations):
        points.append((result[y, x], y, x))
    
    # Sort by score descending
    points.sort(key=lambda p: p[0], reverse=True)
    
    # Non-maximum suppression
    kept = []
    for score, y, x in points:
        is_near = False
        for _, ky, kx in kept:
            if abs(y - ky) < nms_distance and abs(x - kx) < nms_distance:
                is_near = True
                break
        if not is_near:
            kept.append((score, y, x))
    
    return len(kept)


def write_results_csv(results, csv_path):
    """Write counting results to CSV.
    
    Args:
        results: List of dicts with keys 'frame_id', 'coins', 'enemies', 'turtles'
        csv_path: Output CSV path
    """
    import csv
    with open(csv_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['frame_id', 'coins', 'enemies', 'turtles'])
        writer.writeheader()
        for row in results:
            writer.writerow(row)


def is_grayscale_png(filepath):
    """Check if a PNG file is truly grayscale by reading the IHDR color type."""
    with open(filepath, 'rb') as f:
        data = f.read(33)
    if len(data) < 26:
        return False
    # PNG signature is 8 bytes, then IHDR: 4 len + 4 'IHDR' + width(4) + height(4) + bit_depth(1) + color_type(1)
    color_type = data[25]
    return color_type == 0  # 0 = grayscale


def validate_output(csv_path, frame_paths):
    """Validate the output CSV and grayscale images.
    
    Checks:
    - CSV exists with correct columns
    - One row per frame
    - Frame IDs match expected pattern
    - Images are grayscale (PNG color type 0)
    - Counts are non-negative integers
    """
    import csv
    errors = []
    
    if not os.path.exists(csv_path):
        errors.append(f"CSV not found: {csv_path}")
        return errors
    
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames
        if cols != ['frame_id', 'coins', 'enemies', 'turtles']:
            errors.append(f"Wrong columns: {cols}")
        rows = list(reader)
    
    if len(rows) != len(frame_paths):
        errors.append(f"Row count {len(rows)} != frame count {len(frame_paths)}")
    
    for i, row in enumerate(rows):
        expected_id = f"/root/keyframes_{i+1:03d}.png"
        if row['frame_id'] != expected_id:
            errors.append(f"Row {i}: frame_id '{row['frame_id']}' != expected '{expected_id}'")
        for col in ['coins', 'enemies', 'turtles']:
            val = row[col]
            try:
                iv = int(val)
                if iv < 0:
                    errors.append(f"Row {i}: {col}={val} is negative")
            except ValueError:
                errors.append(f"Row {i}: {col}='{val}' is not an integer")
    
    # Check grayscale via PNG header color type
    for i, fp in enumerate(frame_paths):
        if not os.path.exists(fp):
            errors.append(f"Frame missing: {fp}")
            continue
        if not is_grayscale_png(fp):
            errors.append(f"Frame {i+1} is not grayscale: {fp}")
    
    return errors


def run_pipeline(video_path, template_dir, output_dir, csv_path, threshold=0.8):
    """End-to-end pipeline: extract keyframes, grayscale, count objects, write CSV."""
    # Step 1: Extract keyframes
    times = get_keyframe_times(video_path)
    frame_paths = extract_keyframes(video_path, output_dir, times)
    print(f"Extracted {len(frame_paths)} keyframes")
    
    # Step 2: Load templates (grayscale)
    templates = {}
    for name in ['coin', 'enemy', 'turtle']:
        tpath = os.path.join(template_dir, f'{name}.png')
        t = cv2.imread(tpath, cv2.IMREAD_GRAYSCALE)
        if t is None:
            raise ValueError(f"Cannot read template: {tpath}")
        templates[name] = t
        print(f"Template {name}: {t.shape}")
    
    # Step 3: Convert frames to grayscale in-place
    for fp in frame_paths:
        convert_to_grayscale_inplace(fp)
    print("All frames converted to grayscale")
    
    # Step 4-5: Count objects in each frame
    results = []
    for i, fp in enumerate(frame_paths, 1):
        frame = cv2.imread(fp, cv2.IMREAD_GRAYSCALE)
        if frame is None:
            raise ValueError(f"Cannot read frame: {fp}")
        
        counts = {}
        for name in ['coin', 'enemy', 'turtle']:
            count = count_objects(frame, templates[name], threshold=threshold)
            counts[name] = count
        
        row = {
            'frame_id': fp,
            'coins': counts['coin'],
            'enemies': counts['enemy'],
            'turtles': counts['turtle']
        }
        results.append(row)
        print(f"Frame {i:03d}: coins={counts['coin']}, enemies={counts['enemy']}, turtles={counts['turtle']}")
    
    # Step 6: Write CSV
    write_results_csv(results, csv_path)
    print(f"Results written to {csv_path}")
    
    # Validate
    errors = validate_output(csv_path, frame_paths)
    if errors:
        print("VALIDATION ERRORS:")
        for e in errors:
            print(f"  - {e}")
    else:
        print("Validation passed")
    
    return results, errors
