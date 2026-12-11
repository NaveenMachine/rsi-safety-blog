"""Utility functions for the Flink session window skill.

These helpers validate the Java source files and check output format.
"""
import os
import re
import gzip
import sys


def parse_task_event_line(line):
    """Parse a task event CSV line into a dict.
    
    Columns: timestamp, missing_info, jobId, taskIndex, machineId, eventType,
             userName, schedClass, priority, cpuReq, memReq, diskReq, diffMachine
    """
    parts = line.strip().split(',')
    if len(parts) != 13:
        return None
    try:
        return {
            'timestamp': int(parts[0]),
            'missing_info': parts[1],
            'jobId': int(parts[2]),
            'taskIndex': int(parts[3]),
            'machineId': parts[4] if parts[4] else None,
            'eventType': int(parts[5]),
            'userName': parts[6],
            'schedClass': int(parts[7]),
            'priority': int(parts[8]),
            'cpuReq': float(parts[9]) if parts[9] else 0.0,
            'memReq': float(parts[10]) if parts[10] else 0.0,
            'diskReq': float(parts[11]) if parts[11] else 0.0,
            'diffMachine': int(parts[12]) if parts[12] else 0,
        }
    except (ValueError, IndexError):
        return None


def parse_job_event_line(line):
    """Parse a job event CSV line into a dict.
    
    Columns: timestamp, missing_info, jobId, eventType, userName, schedClass, jobName, logicalJobName
    """
    parts = line.strip().split(',')
    if len(parts) != 8:
        return None
    try:
        return {
            'timestamp': int(parts[0]),
            'missing_info': parts[1],
            'jobId': int(parts[2]),
            'eventType': int(parts[3]),
            'userName': parts[4],
            'schedClass': int(parts[5]),
            'jobName': parts[6],
            'logicalJobName': parts[7],
        }
    except (ValueError, IndexError):
        return None


def read_gzipped_csv(path):
    """Read a gzipped CSV file and yield lines."""
    with gzip.open(path, 'rt') as f:
        for line in f:
            yield line


def compute_expected_output(task_path, job_path, session_gap_seconds=600):
    """Compute expected output using a reference implementation.
    
    Returns dict: jobId -> max stage task count (only for finished jobs)
    """
    # Collect all SUBMIT events per job
    submits_by_job = {}  # jobId -> list of timestamps (ms)
    for line in read_gzipped_csv(task_path):
        ev = parse_task_event_line(line)
        if ev is None:
            continue
        if ev['eventType'] == 0:  # SUBMIT
            ts_ms = ev['timestamp'] // 1000  # convert microseconds to milliseconds
            submits_by_job.setdefault(ev['jobId'], []).append(ts_ms)
    
    # Collect finished jobs
    finished_jobs = set()
    for line in read_gzipped_csv(job_path):
        ev = parse_job_event_line(line)
        if ev is None:
            continue
        if ev['eventType'] == 4:  # FINISH
            finished_jobs.add(ev['jobId'])
    
    # Compute session windows per job
    result = {}
    for job_id, timestamps in submits_by_job.items():
        if job_id not in finished_jobs:
            continue
        timestamps.sort()
        # Find sessions: gap > session_gap_seconds means new session
        sessions = []
        current_session = [timestamps[0]]
        for ts in timestamps[1:]:
            if ts - current_session[-1] <= session_gap_seconds * 1000:  # gap in ms
                current_session.append(ts)
            else:
                sessions.append(current_session)
                current_session = [ts]
        sessions.append(current_session)
        
        max_count = max(len(s) for s in sessions)
        result[job_id] = max_count
    
    return result


def validate_output_file(output_path, expected=None):
    """Validate the output file format and optionally compare with expected."""
    errors = []
    results = {}
    
    if not os.path.exists(output_path):
        return [f"Output file does not exist: {output_path}"]
    
    with open(output_path, 'r') as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            # Expected format: (jobId,count)
            m = re.match(r'^\((\d+),\s*(\d+)\)$', line)
            if not m:
                errors.append(f"Line {i}: bad format: {line}")
                continue
            job_id = int(m.group(1))
            count = int(m.group(2))
            if job_id in results:
                errors.append(f"Line {i}: duplicate jobId {job_id}")
            results[job_id] = count
    
    if expected is not None:
        # Check all expected jobs are present
        for job_id, count in expected.items():
            if job_id not in results:
                errors.append(f"Missing jobId {job_id} in output")
            elif results[job_id] != count:
                errors.append(f"JobId {job_id}: expected {count}, got {results[job_id]}")
        # Check no unexpected jobs
        for job_id in results:
            if job_id not in expected:
                errors.append(f"Unexpected jobId {job_id} in output")
    
    return errors


def validate_java_files(workspace_path):
    """Check that required Java files exist and have correct structure."""
    errors = []
    required_files = [
        'src/main/java/clusterdata/query/LongestSessionPerJob.java',
        'src/main/java/clusterdata/datatypes/TaskEvent.java',
        'src/main/java/clusterdata/datatypes/JobEvent.java',
        'src/main/java/clusterdata/utils/AppBase.java',
    ]
    for f in required_files:
        path = os.path.join(workspace_path, f)
        if not os.path.exists(path):
            errors.append(f"Missing required file: {f}")
    
    # Check TaskEvent has required fields
    task_event_path = os.path.join(workspace_path, 'src/main/java/clusterdata/datatypes/TaskEvent.java')
    if os.path.exists(task_event_path):
        with open(task_event_path) as f:
            content = f.read()
        for field in ['timestamp', 'jobId', 'eventType']:
            if field not in content:
                errors.append(f"TaskEvent.java missing field: {field}")
        if 'Serializable' not in content:
            errors.append("TaskEvent.java must implement Serializable")
    
    # Check JobEvent has required fields
    job_event_path = os.path.join(workspace_path, 'src/main/java/clusterdata/datatypes/JobEvent.java')
    if os.path.exists(job_event_path):
        with open(job_event_path) as f:
            content = f.read()
        for field in ['timestamp', 'jobId', 'eventType']:
            if field not in content:
                errors.append(f"JobEvent.java missing field: {field}")
        if 'Serializable' not in content:
            errors.append("JobEvent.java must implement Serializable")
    
    # Check main job file
    main_path = os.path.join(workspace_path, 'src/main/java/clusterdata/query/LongestSessionPerJob.java')
    if os.path.exists(main_path):
        with open(main_path) as f:
            content = f.read()
        if 'LongestSessionPerJob' not in content:
            errors.append("Main class name must be LongestSessionPerJob")
        if 'AppBase' not in content:
            errors.append("Must extend AppBase")
    
    return errors
