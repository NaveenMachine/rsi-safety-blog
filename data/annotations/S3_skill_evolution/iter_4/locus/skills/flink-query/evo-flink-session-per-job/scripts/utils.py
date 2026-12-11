"""
Reference implementation + validators for the "longest SUBMIT session per finished job"
problem over the Google cluster-usage traces (clusterdata-2011-2) schema.

Data schema (from format.pdf):
  task_events CSV (13 fields, comma separated, gzipped):
    1 timestamp (microseconds)  2 missing_info  3 job_id  4 task_index  5 machine_id
    6 event_type  7 user  8 sched_class  9 priority  10 cpu  11 mem  12 disk  13 (extra)
  job_events CSV (9 fields, comma separated, gzipped):
    1 timestamp  2 missing_info  3 job_id  4 event_type  5 user  6 sched_class
    7 job_name  8 logical_job_name  9 (extra)

Event type codes:
  0 SUBMIT, 1 SCHEDULE, 2 EVICT, 3 FAIL, 4 FINISH, 5 KILL, 6 LOST, 7 UPDATE_PENDING, 8 UPDATE_RUNNING

Definition:
  A "stage" (session) is a run of task SUBMIT events for one job separated by gaps < inactivity_gap.
  A stage ends when there is an inactivity period of inactivity_gap with NO SUBMIT events.
  A gap of EXACTLY inactivity_gap closes the stage (>= gap ends session). 10 min = 600 s = 600_000_000 us.
  A job is reported only if it has a FINISH (event_type 4) job event.
  Repeated SUBMITs of the same task (e.g. after fail/evict) are each counted separately.
  Output per job: (jobId, max_stage_task_count) as "(jobId,count)". Order not required.
"""
import gzip
import io
import re
from collections import defaultdict

SUBMIT = 0
FINISH = 4

# 10 minutes in microseconds
DEFAULT_INACTIVITY_US = 10 * 60 * 1_000_000  # 600_000_000


def _open_gz(path):
    """Open a (possibly gzipped) CSV path for text reading."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return open(path, "r", encoding="utf-8", errors="replace")


def parse_task_submits(task_path):
    """Yield (timestamp_us:int, job_id:str) for every task SUBMIT event.

    Robust to the published schema: timestamp=col0, job_id=col2, event_type=col5.
    Malformed rows (wrong field count / non-numeric) are skipped, not shifted.
    """
    with _open_gz(task_path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 6:
                continue
            try:
                ts = int(parts[0])
            except ValueError:
                continue
            job_id = parts[2]
            try:
                etype = int(parts[5])
            except ValueError:
                continue
            if etype == SUBMIT:
                yield ts, job_id


def parse_finished_jobs(job_path):
    """Return the set of job_ids that have a FINISH (event_type 4) job event.

    job_id=col2, event_type=col3.
    """
    finished = set()
    with _open_gz(job_path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 4:
                continue
            job_id = parts[2]
            try:
                etype = int(parts[3])
            except ValueError:
                continue
            if etype == FINISH:
                finished.add(job_id)
    return finished


def longest_session_count(submit_events, inactivity_us=DEFAULT_INACTIVITY_US):
    """Given an iterable of (ts_us, job_id) SUBMIT events sorted by ts_us (globally),
    return {job_id: max_stage_task_count}.

    Sessions are keyed per job. A new session starts for a job when the gap since
    its previous SUBMIT is >= inactivity_us. Each SUBMIT is counted once (repeated
    submits of the same task are distinct events and counted separately).
    """
    per_job = defaultdict(list)
    for ts, job_id in submit_events:
        per_job[job_id].append(ts)

    result = {}
    for job_id, ts_list in per_job.items():
        # input is globally sorted by ts, so per-job lists are already sorted
        max_stage = 0
        cur = 0
        prev = None
        for ts in ts_list:
            if prev is None:
                cur = 1
            elif (ts - prev) >= inactivity_us:
                if cur > max_stage:
                    max_stage = cur
                cur = 1
            else:
                cur += 1
            prev = ts
        if cur > max_stage:
            max_stage = cur
        result[job_id] = max_stage
    return result


def compute_expected(task_path, job_path, inactivity_us=DEFAULT_INACTIVITY_US):
    """End-to-end reference: return {job_id: max_stage_count} for FINISHED jobs only."""
    finished = parse_finished_jobs(job_path)
    sessions = longest_session_count(parse_task_submits(task_path), inactivity_us)
    return {j: c for j, c in sessions.items() if j in finished}


def format_lines(expected):
    """Format {job_id: count} as the required tuple lines "(jobId,count)"."""
    return ["(%s,%d)" % (j, c) for j, c in sorted(expected.items())]


def parse_output_lines(text):
    """Parse output text into {job_id:int, count:int}. Tolerates whitespace."""
    result = {}
    pat = re.compile(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)")
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = pat.search(line)
        if m:
            result[int(m.group(1))] = int(m.group(2))
    return result


def validate_output(output_path, expected, tolerance=0):
    """Compare an output file against the expected mapping.

    Returns (ok: bool, report: str). Fails closed on any count mismatch or
    missing/extra job. tolerance allows a small absolute count difference.
    """
    with open(output_path, "r", encoding="utf-8") as f:
        text = f.read()
    got = parse_output_lines(text)
    exp = {int(j): c for j, c in expected.items()}

    problems = []
    for j, c in exp.items():
        if j not in got:
            problems.append("missing job %d (expected count %d)" % (j, c))
        elif abs(got[j] - c) > tolerance:
            problems.append("job %d: got %d expected %d" % (j, got[j], c))
    for j in got:
        if j not in exp:
            problems.append("unexpected job %d (got count %d)" % (j, got[j]))

    ok = len(problems) == 0
    report = "OK: %d jobs match" % len(exp) if ok else ("FAIL (%d problems):\n" % len(problems) + "\n".join(problems[:50]))
    return ok, report
