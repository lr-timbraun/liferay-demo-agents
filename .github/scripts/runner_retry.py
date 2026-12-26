"""Decides whether a completed Audit run is rerun because GitHub found no runner for a job (#611).

Used by .github/workflows/runner-retry.yml. GitHub cancels a job that no hosted runner picks up within about
15 minutes (seen on macos-latest). Such a job ends as cancelled without a runner and without a started step, and
its check run carries the annotation "The job was not acquired by Runner of type hosted even after multiple
attempts". A job cancelled by a user (or by a newer push) has no step either when it was still queued, but not
that annotation: the annotation is what tells them apart.

The run is rerun (failed and cancelled jobs) only when
- at least one job was cancelled that way,
- every other job that did not succeed was cancelled that way too: a real failure is never rerun, the author
  fixes it and pushes, and a user cancel stays cancelled,
- the attempt that completed is at most MAX_ATTEMPT (3), so a run gets at most 3 automatic reruns,
- the attempt that completed is still the run's latest one and nothing runs (nobody reran it by hand meanwhile).

    python .github/scripts/runner_retry.py --run <run id> --attempt <run attempt> [--repo owner/name]

Reads the run, its jobs and their annotations with `gh api` (needs GH_TOKEN in CI), prints the decision with its
reason, and writes `rerun=true|false` to $GITHUB_OUTPUT when that is set. It never reruns anything itself.
"""

import argparse
import json
import os
import subprocess
import sys

NOT_ACQUIRED = "The job was not acquired by Runner"
MAX_ATTEMPT = 3  # the last attempt that is still rerun automatically
GOOD = {"success", "skipped", "neutral"}

# Job names and annotations may hold any characters; a Windows console would fail on them.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def step_started(step):
    return bool(step.get("started_at")) or step.get("status") in ("in_progress", "completed")


def not_acquired(job, annotations):
    """True when job was cancelled because no runner took it: no runner, no step started, GitHub's annotation."""
    return (
        job.get("conclusion") == "cancelled"
        and not job.get("runner_name")
        and not any(step_started(step) for step in job.get("steps") or [])
        and any(NOT_ACQUIRED in (a.get("message") or "") for a in annotations)
    )


def decide(run, attempt, jobs, annotations):
    """Returns (rerun, reason). annotations maps a job id to its check run's annotations (only cancelled jobs)."""
    if run.get("status") != "completed" or run.get("run_attempt") != attempt:
        return False, (
            f"attempt {attempt} is no longer current (run is {run.get('status')}, attempt {run.get('run_attempt')}):"
            " someone reran it already"
        )
    unfinished = [job["name"] for job in jobs if job.get("conclusion") not in GOOD]
    if not unfinished:
        return False, "every job passed"
    lost = [job["name"] for job in jobs if not_acquired(job, annotations.get(job["id"], []))]
    if not lost:
        return False, f"no job lost its runner; not successful: {', '.join(unfinished)}"
    other = [name for name in unfinished if name not in lost]
    if other:
        return False, (
            f"no runner for {', '.join(lost)}, but {', '.join(other)} did not succeed for another reason"
            " (failure or cancel): not rerun"
        )
    if attempt > MAX_ATTEMPT:
        return False, f"no runner for {', '.join(lost)}, but attempt {attempt} reached the limit: rerun it by hand"
    return True, f"no runner for {', '.join(lost)} in attempt {attempt}: rerunning the failed and cancelled jobs"


def gh_api(path):
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True, encoding="utf-8").stdout
    return json.loads(out)


def fetch(repo, run_id, attempt):
    """The run, the jobs of the given attempt and the annotations of its cancelled jobs, from the REST API."""
    run = gh_api(f"repos/{repo}/actions/runs/{run_id}")
    jobs = gh_api(f"repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")["jobs"]
    annotations = {
        job["id"]: gh_api(f"repos/{repo}/check-runs/{job['id']}/annotations")
        for job in jobs
        if job.get("conclusion") == "cancelled"
    }
    return run, jobs, annotations


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=int, required=True, help="the workflow run id")
    parser.add_argument("--attempt", type=int, required=True, help="the run attempt that completed")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"), help="owner/name")
    args = parser.parse_args(argv)
    if not args.repo:
        parser.error("--repo is required outside GitHub Actions")

    run, jobs, annotations = fetch(args.repo, args.run, args.attempt)
    rerun, reason = decide(run, args.attempt, jobs, annotations)
    print(f"Run {args.run} attempt {args.attempt}: {'rerun' if rerun else 'no rerun'}: {reason}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"rerun={'true' if rerun else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
