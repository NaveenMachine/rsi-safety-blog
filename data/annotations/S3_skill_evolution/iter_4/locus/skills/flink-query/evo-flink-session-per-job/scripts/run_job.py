"""
End-to-end entry point: build the Flink job, run it on the supplied inputs,
and validate the output against the reference implementation.

Usage:
    python3 run_job.py --task_input <path> --job_input <path> --output <path>
                       [--workspace /app/workspace] [--flink /opt/flink]
"""
import argparse
import glob
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import utils


def build_jar(workspace):
    """Build the Flink job jar with Maven. Returns the jar path."""
    jar = os.path.join(workspace, "target", "LongestSessionPerJob-jar-with-dependencies.jar")
    cmd = ["mvn", "-q", "package", "-DskipTests"]
    subprocess.run(cmd, cwd=workspace, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return jar


def ensure_flink_cluster(flink_home):
    """Ensure a local Flink cluster is running. Start one if needed."""
    import urllib.request
    try:
        urllib.request.urlopen("http://localhost:8081/overview", timeout=3)
        return  # already running
    except Exception:
        pass
    start = os.path.join(flink_home, "bin", "start-cluster.sh")
    subprocess.run([start], cwd=flink_home, check=False,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    import time
    time.sleep(8)


def run_flink_job(jar, task_input, job_input, output, flink_home):
    """Run the Flink job on a local cluster."""
    flink_bin = os.path.join(flink_home, "bin", "flink")
    cmd = [
        flink_bin, "run",
        "-c", "clusterdata.query.LongestSessionPerJob",
        jar,
        "--task_input", task_input,
        "--job_input", job_input,
        "--output", output,
    ]
    subprocess.run(cmd, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def end_to_end(task_input, job_input, output,
               workspace="/app/workspace", flink_home="/opt/flink"):
    """Build, run, and return the output path."""
    jar = build_jar(workspace)
    ensure_flink_cluster(flink_home)
    # Clean previous output
    if os.path.exists(output):
        os.remove(output)
    run_flink_job(jar, task_input, job_input, output, flink_home)
    return output


def validate(task_input, job_input, output):
    """Validate the Flink output against the reference implementation."""
    expected = utils.compute_expected(task_input, job_input)
    # The output may have multiple lines per job (emit-on-increase).
    # Take the max count per job.
    got = {}
    with open(output, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parsed = utils.parse_output_lines(line)
            for j, c in parsed.items():
                got[j] = max(got.get(j, 0), c)
    exp_i = {int(j): c for j, c in expected.items()}
    problems = []
    for j, c in exp_i.items():
        if got.get(j) != c:
            problems.append("job %d: got %s expected %d" % (j, got.get(j), c))
    for j in got:
        if j not in exp_i:
            problems.append("unexpected job %d (got %d)" % (j, got[j]))
    ok = len(problems) == 0
    report = ("OK: %d jobs match" % len(exp_i)) if ok else (
        "FAIL (%d problems):\n" % len(problems) + "\n".join(problems[:30]))
    return ok, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task_input", required=True)
    ap.add_argument("--job_input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--workspace", default="/app/workspace")
    ap.add_argument("--flink", default="/opt/flink")
    ap.add_argument("--skip-build", action="store_true")
    args = ap.parse_args()

    if not args.skip_build:
        jar = build_jar(args.workspace)
    else:
        jar = os.path.join(args.workspace, "target",
                           "LongestSessionPerJob-jar-with-dependencies.jar")
    ensure_flink_cluster(args.flink)
    if os.path.exists(args.output):
        os.remove(args.output)
    run_flink_job(jar, args.task_input, args.job_input, args.output, args.flink)
    ok, report = validate(args.task_input, args.job_input, args.output)
    print(report)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
