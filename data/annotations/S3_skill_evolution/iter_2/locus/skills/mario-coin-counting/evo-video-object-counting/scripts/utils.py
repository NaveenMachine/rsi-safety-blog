"""Utility functions for video object counting via template matching."""
import cv2
import numpy as np
import os
import subprocess


def extract_keyframes(video_path, output_dir, prefix="keyframes"):
    """Extract codec keyframes (I-frames) from a video in presentation order.
    
    Uses ffprobe to identify keyframes by their I-frame type.
    Falls back to scene-change detection if ffprobe is unavailable.
    
    Returns list of (frame_index, output_path) in timeline order.
    """
    os.makedirs(output_dir, exist_ok=True)
    
    keyframe_indices = _find_keyframe_indices_ffmpeg(video_path)
    
    if keyframe_indices is None:
        # Fallback: use OpenCV scene-change detection
        cap = cv2.VideoCapture(video_path)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        keyframe_indices = _find_keyframe_indices_opencv(cap, total_frames)
        cap.release()
    
    # Re-open and extract specific frames
    cap = cv2.VideoCapture(video_path)
    results = []
    for idx, frame_idx in enumerate(keyframe_indices):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if ret:
            out_path = os.path.join(output_dir, f"{prefix}_{idx+1:03d}.png")
            cv2.imwrite(out_path, frame)
            results.append((frame_idx, out_path))
    cap.release()
    return results


def _find_keyframe_indices_ffmpeg(video_path):
    """Use ffprobe to find keyframe (I-frame) indices from the video stream.
    
    The ffprobe CSV output format for frame=pict_type,pts_time,best_effort_timestamp_time
    produces columns in the order: pts_time, best_effort_timestamp_time, pict_type
    (pict_type is the LAST field).
    """
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-select_streams", "v:0",
             "-show_entries", "frame=pict_type,pts_time,best_effort_timestamp_time",
             "-of", "csv=p=0", video_path],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode != 0:
            return None
        
        keyframe_timestamps = []
        for line in result.stdout.strip().split('\n'):
            if not line:
                continue
            parts = line.strip().split(',')
            if len(parts) >= 3:
                # Format: pts_time,best_effort_timestamp_time,pict_type
                pts_time = parts[0].strip()
                pict_type = parts[-1].strip()  # pict_type is the last field
                if pict_type == 'I' and pts_time and pts_time != 'N/A':
                    try:
                        keyframe_timestamps.append(float(pts_time))
                    except ValueError:
                        pass
        
        if not keyframe_timestamps:
            return None
        
        # Get FPS to convert timestamps to frame indices
        cap = cv2.VideoCapture(video_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        
        if fps <= 0:
            return None
        
        frame_indices = [min(int(round(t * fps)), total_frames - 1) for t in keyframe_timestamps]
        return frame_indices
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        return None


def _find_keyframe_indices_opencv(cap, total_frames):
    """Fallback: detect keyframes via scene change (large pixel difference)."""
    keyframe_indices = [0]  # Always include first frame
    ret, prev_frame = cap.read()
    
    threshold = 15.0  # Mean absolute difference threshold
    
    for i in range(1, total_frames):
        ret, frame = cap.read()
        if not ret:
            break
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
        
        diff = cv2.absdiff(gray, prev_gray)
        mean_diff = np.mean(diff)
        
        if mean_diff > threshold:
            keyframe_indices.append(i)
        
        prev_frame = frame
    
    return keyframe_indices


def convert_to_grayscale_inplace(image_path):
    """Convert an image to grayscale in-place, overwriting the original file."""
    img = cv2.imread(image_path)
    if img is None:
        raise RuntimeError(f"Cannot read image: {image_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cv2.imwrite(image_path, gray)


def count_objects_template_match(scene_path, template_path, threshold=0.8, nms_ratio=0.5):
    """Count objects in a scene using template matching with NMS.
    
    Both scene and template are converted to grayscale before matching.
    Uses normalized cross-correlation and non-maximum suppression to
    count distinct objects.
    
    Args:
        scene_path: Path to the scene image
        template_path: Path to the template image
        threshold: Minimum correlation score for a valid match
        nms_ratio: NMS distance as fraction of template width
    
    Returns:
        Number of detected objects
    """
    scene = cv2.imread(scene_path, cv2.IMREAD_GRAYSCALE)
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    
    if scene is None or template is None:
        raise RuntimeError(f"Cannot read images: scene={scene_path}, template={template_path}")
    
    th, tw = template.shape[:2]
    sh, sw = scene.shape[:2]
    
    if th > sh or tw > sw:
        return 0
    
    # Perform template matching
    result = cv2.matchTemplate(scene, template, cv2.TM_CCOEFF_NORMED)
    
    # Apply NMS: find local maxima above threshold
    locations = np.where(result >= threshold)
    if len(locations[0]) == 0:
        return 0
    
    # Collect all points and scores
    points = []
    for pt in zip(*locations[::-1]):
        points.append((pt[0], pt[1], result[pt[1], pt[0]]))
    
    # Sort by score descending
    points.sort(key=lambda x: x[2], reverse=True)
    
    # NMS distance based on template width
    nms_dist = max(1, int(tw * nms_ratio))
    
    # Apply non-maximum suppression
    selected = []
    suppressed = np.zeros((sh, sw), dtype=bool)
    
    for x, y, score in points:
        if suppressed[y, x]:
            continue
        selected.append((x, y, score))
        # Suppress nearby points
        y1, y2 = max(0, y - nms_dist), min(sh, y + nms_dist + 1)
        x1, x2 = max(0, x - nms_dist), min(sw, x + nms_dist + 1)
        suppressed[y1:y2, x1:x2] = True
    
    return len(selected)


def run_pipeline(video_path, output_dir, template_paths, csv_path, prefix="keyframes"):
    """End-to-end pipeline: extract keyframes, convert to grayscale, count objects, write CSV.
    
    Args:
        video_path: Path to the input video
        output_dir: Directory to store extracted keyframes
        template_paths: Dict mapping object name to template image path
        csv_path: Path to write the results CSV
        prefix: Prefix for keyframe filenames
    
    Returns:
        List of result rows (frame_id, counts...)
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # Clean up any previous keyframes
    for f in os.listdir(output_dir):
        if f.startswith(f"{prefix}_") and f.endswith(".png"):
            os.remove(os.path.join(output_dir, f))
    
    # Step 1: Extract keyframes
    keyframes = extract_keyframes(video_path, output_dir, prefix=prefix)
    print(f"Extracted {len(keyframes)} keyframes")
    
    # Step 2: Convert each keyframe to grayscale in-place
    for frame_idx, path in keyframes:
        convert_to_grayscale_inplace(path)
        print(f"Converted to grayscale: {path}")
    
    # Step 3: Count objects in each keyframe
    results = []
    for frame_idx, path in keyframes:
        row = {"frame_id": path}
        for obj_name, tmpl_path in template_paths.items():
            count = count_objects_template_match(path, tmpl_path)
            row[obj_name] = count
            print(f"  {os.path.basename(path)}: {obj_name}={count}")
        results.append(row)
    
    # Step 4: Write CSV
    import csv
    columns = ["frame_id"] + list(template_paths.keys())
    with open(csv_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in results:
            writer.writerow(row)
    print(f"CSV written to {csv_path}")
    
    return results


def validate_output(csv_path, output_dir, prefix="keyframes"):
    """Validate the output CSV and keyframe images.
    
    Checks:
    - CSV exists with correct columns
    - Each frame_id file exists
    - Frame files are grayscale (single channel)
    - Frame IDs follow the naming pattern and are in order
    - One record per keyframe
    """
    import csv
    
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        columns = reader.fieldnames
    
    assert "frame_id" in columns, f"Missing frame_id column, got {columns}"
    assert len(rows) > 0, "CSV has no data rows"
    
    for i, row in enumerate(rows):
        fid = row["frame_id"]
        # Check naming pattern
        expected = f"{output_dir}/{prefix}_{i+1:03d}.png"
        assert fid == expected, f"Frame ID mismatch: {fid} != {expected}"
        assert os.path.exists(fid), f"File not found: {fid}"
        
        # Check grayscale
        img = cv2.imread(fid, cv2.IMREAD_UNCHANGED)
        assert img is not None, f"Cannot read: {fid}"
        assert len(img.shape) == 2, f"Not grayscale (shape={img.shape}): {fid}"
        
        # Check count columns are integers
        for col in columns[1:]:
            val = row[col]
            assert val.isdigit(), f"Non-integer value in {col}: {val}"
    
    print(f"Validation passed: {len(rows)} rows, columns={columns}")
    return True
