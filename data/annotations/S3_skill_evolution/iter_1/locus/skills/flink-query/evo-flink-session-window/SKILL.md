---
name: evo-flink-session-window
description: "Implement Flink jobs that compute session windows over event-time streams from gzipped CSV data (Google cluster traces). Covers data type classes, CSV parsing with gzip, session window aggregation via KeyedProcessFunction, and joining with lifecycle events. Use when building Flink streaming jobs over cluster trace data with session windows and event-time semantics."
---

# Flink Session Window over Cluster Trace Data

## When to use
- Implementing a Flink job that groups events into session windows per key
- Parsing gzipped CSV files from the Google cluster-usage traces dataset
- Joining session window results with lifecycle completion events

## Data Schema (Google cluster-usage traces v2.1)

### Task Events CSV (13 columns, comma-separated, no header)
1. timestamp (microseconds, 64-bit int)
2. missing_info (empty or int)
3. jobId (64-bit int)
4. taskIndex (int)
5. machineId (empty or 64-bit int)
6. eventType (int: 0=SUBMIT, 1=SCHEDULE, 2=EVICT, 3=FAIL, 4=FINISH, 5=KILL, 6=LOST, 7=UPDATE_PENDING, 8=UPDATE_RUNNING)
7. userName (base64 hash)
8. schedulingClass (int)
9. priority (int)
10. cpuRequest (float)
11. memRequest (float)
12. diskRequest (float)
13. diffMachineConstraint (int 0/1)

### Job Events CSV (8 columns, comma-separated, no header)
1. timestamp (microseconds, 64-bit int)
2. missing_info (empty or int)
3. jobId (64-bit int)
4. eventType (int: 0=SUBMIT, 1=SCHEDULE, 2=EVICT, 3=FAIL, 4=FINISH, 5=KILL, 6=LOST, 7=UPDATE_PENDING, 8=UPDATE_RUNNING)
5. userName (base64 hash)
6. schedulingClass (int)
7. jobName (base64 hash)
8. logicalJobName (base64 hash)

## Key Implementation Decisions

1. **Timestamps are in MICROSECONDS** - convert to milliseconds: `ts / 1000`
2. **Session gap**: 10 minutes = 600000 ms
3. **Only SUBMIT events** (eventType == 0) define stage activity
4. **Repeated SUBMITs count separately** - each SUBMIT is a separate event
5. **"Once the job has finished"** - only output for jobs with FINISH events (eventType == 4)
6. **Output format**: `(jobId,maxTaskCount)` one per line

## Critical Flink Implementation Pattern

### Why not use Flink's built-in session windows?
Flink's `EventTimeSessionWindows` + `ProcessWindowFunction` loses the key in the output stream, making it impossible to use `KeyedCoProcessFunction` for joining. The `union()` of two streams can also cause ordering issues where FINISH events arrive before all SUBMITs are processed.

### Working pattern: Single Combined Source + KeyedProcessFunction

1. **Create a single SourceFunction** that reads task events first (emitting SUBMITs), then job events (emitting FINISHes with a very large timestamp like `Long.MAX_VALUE / 2`)
2. **Key by jobId** on the combined stream
3. **Use a KeyedProcessFunction** that:
   - Tracks the last SUBMIT time and current session count per job
   - When gap > session_size, closes the current session and starts a new one
   - On FINISH event, closes the current session, computes max, and emits the result
   - Uses ValueState for: lastSubmitTime, currentSessionCount, maxSessionCount, jobFinished
4. **Set parallelism to 1** to ensure single-threaded processing

### Code Structure

```
package clusterdata.query;

public class LongestSessionPerJob extends AppBase {
    // UnifiedEvent: timestampMs, jobId, eventType (0=SUBMIT, 4=FINISH)
    
    // CombinedSource: reads task CSV (SUBMITs) then job CSV (FINISHes)
    //   - Task events: eventType==0 -> UnifiedEvent(ts/1000, jobId, 0)
    //   - Job events: eventType==4 -> UnifiedEvent(Long.MAX_VALUE/2, jobId, 4)
    
    // SessionTracker: KeyedProcessFunction<Long, UnifiedEvent, String>
    //   - On SUBMIT: update session tracking
    //   - On FINISH: emit (jobId, maxCount) and mark as finished
}
```

### Data Type Classes

```java
// TaskEvent: timestamp, jobId, taskIndex, eventType, userName, schedulingClass, priority
// JobEvent: timestamp, jobId, eventType, userName, schedulingClass, jobName, logicalJobName
// Both implement Serializable, have getTimestampMs() returning timestamp/1000
```

## Flink API Notes (Flink 1.18-1.20)
- Use `env.addSource()` with custom SourceFunction for file reading
- Use `GZIPInputStream` + `BufferedReader` for reading .gz files
- Use `synchronized(ctx.getCheckpointLock())` when collecting from source
- Use `WatermarkStrategy.forMonotonousTimestamps()` for event time
- Use `keyBy(e -> e.jobId)` for per-job processing
- Use `env.setParallelism(1)` for deterministic single-threaded processing
- Use `result.writeAsText(outputPath)` for file output

## Validation Checklist
- [ ] Compiles with `mvn package`
- [ ] Runs on Flink without errors
- [ ] Output file has correct format: `(jobId,count)` per line
- [ ] Session gap is exactly 10 minutes (600000 ms)
- [ ] Only SUBMIT events are counted
- [ ] Only finished jobs are in output
- [ ] Repeated SUBMITs for same task are counted separately
- [ ] Output count matches reference implementation
