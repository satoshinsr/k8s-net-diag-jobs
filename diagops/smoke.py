"""Live checks of the Job, its exit codes and the schedule."""

from __future__ import annotations

import json
import time

from . import jobs
from .kube import Kubectl

BROKEN = "net-diag-smoke-broken"
INVALID = "net-diag-smoke-invalid"
Result = tuple[str, bool, str]


def config_map(name: str, text: str) -> str:
    return json.dumps({"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": name}, "data": {"checks.json": text}})


def check_exit_codes(kubectl: Kubectl) -> list[Result]:
    wrong = {"checks": [{"name": "nobody listens here", "type": "tcp", "host": "diag-target", "port": 9090, "timeout": 2}]}
    kubectl.ok("apply", "-f", "-", stdin=config_map(BROKEN, json.dumps(wrong)))
    kubectl.ok("apply", "-f", "-", stdin=config_map(INVALID, "{not json"))
    cases = [("shipped checks", jobs.CHECKS, 0), ("a failing check", BROKEN, 1), ("an unusable check list", INVALID, 2)]
    started = []
    try:
        for label, name, expected in cases:
            started.append((label, expected, jobs.start(kubectl, name)))
        results = []
        for label, expected, job in started:
            code, _ = jobs.finish(kubectl, job)
            results.append((f"{label} exits with {expected}", code == expected, f"exit code {code}"))
        return results
    finally:
        for _, _, job in started:
            jobs.delete(kubectl, job)
        kubectl.ok("delete", "configmap", BROKEN, INVALID, "--ignore-not-found")


def scheduled(kubectl: Kubectl) -> set[str]:
    items = json.loads(kubectl.ok("get", "jobs", "-o", "json"))["items"]
    return {
        job["metadata"]["name"] for job in items
        if any(o["kind"] == "CronJob" for o in job["metadata"].get("ownerReferences", []))
    }


def set_schedule(kubectl: Kubectl, schedule: str) -> None:
    kubectl.ok("patch", "cronjob", "net-diag", "--type=merge", "-p", json.dumps({"spec": {"schedule": schedule}}))


def check_schedule(kubectl: Kubectl, seconds: float = 90) -> Result:
    """Run the CronJob every minute until it fires once, then put its schedule back."""
    original = json.loads(kubectl.ok("get", "cronjob", "net-diag", "-o", "json"))["spec"]["schedule"]
    before = scheduled(kubectl)
    set_schedule(kubectl, "* * * * *")
    try:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            fresh = scheduled(kubectl) - before
            if fresh:
                code, _ = jobs.finish(kubectl, min(fresh))
                return "the CronJob starts a Job on schedule", code == 0, f"exit code {code}"
            time.sleep(2)
        return "the CronJob starts a Job on schedule", False, f"nothing started in {seconds:g} seconds"
    finally:
        set_schedule(kubectl, original)


def run_all(kubectl: Kubectl, cron: bool) -> list[Result]:
    results = check_exit_codes(kubectl)
    if cron:
        results.append(check_schedule(kubectl))
    return results
