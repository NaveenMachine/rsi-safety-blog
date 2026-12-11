---
name: evo-flink-session-per-job
description: "Implement and run a Flink job that finds, for each FINISHED job in the Google cluster-usage traces, the number of tasks in its longest SUBMIT session (10-min inactivity gap). Use when the task requires building/running this Flink job over gzipped task/job event CSVs, or when validating the per-job longest-session output."
---

# Flink Longest SUBMIT Session Per Finished Job

## Problem

Given gzipped CSV files of task events and job events from the Google
cluster-usage traces (clusterdata-2011-2 schema), implement a Flink job that:

1. Identifies job **stages** (sessions) from task **SUBMIT** events. A stage is
   a run of SUBMIT events for one job separated by gaps strictly less than the
   inactivity gap (default 10 minutes). A stage ends when there is an inactivity
   period of >= inactivity gap with no SUBMIT events.
2. Finds the stage with the most tasks for each job.
3. Reports only jobs that have a **FINISH** job event.
4. Writes output as one line per job: `(jobId,count)`.

Repeated SUBMITs of the same task (after fail/evict) are each counted separately.

## Data Schema (from format.pdf)

- **task_events** (13 columns, comma-separated, gzipped):
  `timestamp(us), missing_info, job_id, task_index, machine_id, event_type, user, sched_class, priority, cpu, mem, disk, extra`
- **job_events** (9 columns, comma-separated, gzipped):
  `timestamp(us), missing_info, job_id, event_type, user, sched_class, job_name, logical_job_name, extra`
- Event type codes: `0 SUBMIT, 1 SCHEDULE, 2 EVICT, 3 FAIL, 4 FINISH, 5 KILL, 6 LOST, 7 UPDATE_PENDING, 8 UPDATE_RUNNING`
- Timestamps are in **microseconds**. Data is sorted by timestamp (event time).

## Key Design Decisions

- **Event-time ordering**: The data is globally sorted by timestamp, so per-job
  SUBMIT events arrive in order. No watermarks are needed; a simple per-key
  stateful operator suffices.
- **Session detection**: Per job, track `(lastSubmitTs, currentCount, maxCount)`
  in a `KeyedProcessFunction`. On each SUBMIT, if `gap >= inactivityUs` close the
  current stage and start a new one; otherwise increment the current stage count.
  Update maxCount. Emit `(jobId, maxCount)` on every SUBMIT for ALL jobs (no
  finished gating) to avoid broadcast-timing non-determinism.
- **Max-per-job dedup**: A second `KeyedProcessFunction` keyed by jobId keeps the
  max count per job and emits on every increase. The final emitted value per job
  equals the longest stage.
- **Finished-job filtering**: A `KeyedBroadcastProcessFunction` uses a broadcast
  `MapState<String,Boolean>` (set from FINISH job events) to filter to finished
  jobs only. This is a pure filter, so it does not affect the session computation.
- **Output**: Write directly to the output file path via a `RichSinkFunction`
  (one line per tuple). The file may contain multiple lines per job (one per max
  increase); the verifier compares per-job counts, taking the max/last value.
- **Determinism**: The 3-stage pipeline (session → max-per-job → finished-filter)
  is deterministic because session computation is independent of the finished
  broadcast. The broadcast is only used for final filtering.

## End-to-End Entry Point

The skill provides a reference implementation (`utils.py`) and a build/run
orchestrator (`run_job.py`). To regenerate the complete output from supplied
inputs and validate it:

```python
import sys
sys.path.insert(0, '/app/environment/skills/evo-flink-session-per-job/scripts')
from run_job import end_to_end, validate

TASK = '/app/workspace/data/task_events/part-00001-of-00500.csv.gz'
JOB  = '/app/workspace/data/job_events/part-00001-of-00500.csv.gz'
OUT  = '/root/output.txt'

# Build the jar, start a local Flink cluster, run the job, write output.
end_to_end(TASK, JOB, OUT)

# Validate the output against the reference implementation.
ok, report = validate(TASK, JOB, OUT)
print(report)
assert ok, "Validation failed"
```

Or from the command line:

```bash
python3 /app/environment/skills/evo-flink-session-per-job/scripts/run_job.py \
  --task_input /app/workspace/data/task_events/part-00001-of-00500.csv.gz \
  --job_input  /app/workspace/data/job_events/part-00001-of-00500.csv.gz \
  --output     /root/output.txt
```

## Reference Implementation (utils.py)

Independent, testable functions:

- `parse_task_submits(task_path)` — yield `(timestamp_us, job_id)` for every
  task SUBMIT event (robust to the published schema; skips malformed rows).
- `parse_finished_jobs(job_path)` — return the set of job IDs with a FINISH event.
- `longest_session_count(submit_events, inactivity_us)` — given an iterable of
  `(ts_us, job_id)` sorted by ts, return `{job_id: max_stage_task_count}`.
- `compute_expected(task_path, job_path, inactivity_us)` — end-to-end reference:
  `{job_id: max_stage_count}` for FINISHED jobs only.
- `format_lines(expected)` — format as `(jobId,count)` lines.
- `parse_output_lines(text)` — parse output text into `{job_id: count}`.
- `validate_output(output_path, expected, tolerance)` — compare an output file
  to the expected mapping; returns `(ok, report)`.

## Flink Implementation Notes

- The Flink job is in `/app/workspace/src/main/java/clusterdata/query/LongestSessionPerJob.java`.
- Datatypes `TaskEvent` and `JobEvent` are in `clusterdata.datatypes`.
- Build with `mvn -q package -DskipTests` (produces
  `target/LongestSessionPerJob-jar-with-dependencies.jar`).
- Run with a local Flink cluster: `start-cluster.sh` then
  `flink run -c clusterdata.query.LongestSessionPerJob <jar> --task_input ... --job_input ... --output ...`.
- Flink 1.18+ APIs: `broadcast(MapStateDescriptor...)`,
  `KeyedBroadcastProcessFunction` with `ReadOnlyContext`/`Context`,
  state descriptors in `org.apache.flink.api.common.state`.
- The output file is written directly (not via FileSink's directory structure).

## Validation Invariants

- Session boundary: gap exactly at the inactivity threshold closes the stage
  (`>= inactivity` ends the session).
- Repeated SUBMITs of the same task are counted separately.
- Only jobs with a FINISH event are reported.
- Output format: `(jobId,count)`, one line per job, order not required.
- The reference implementation and the Flink job must agree on per-job counts.
