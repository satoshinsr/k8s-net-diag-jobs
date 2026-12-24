"""Create Jobs, wait for them and read their results."""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import yaml

from .kube import Kubectl, OpsError, must

ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "net-diag"
IMAGE = "k8s-net-diag:0.1.0"
CHECKS = "net-diag-checks"


def build() -> None:
    # Provenance adds a second manifest that some kind and Docker combinations fail to load.
    must(["docker", "build", "--provenance=false", "-t", IMAGE, str(ROOT / "app")], timeout=600)


def load(cluster: str) -> None:
    must(["kind", "load", "docker-image", IMAGE, "--name", cluster], timeout=300)


def deploy(kubectl: Kubectl) -> None:
    kubectl.ok("apply", "-k", str(ROOT / "manifests"))
    kubectl.ok("rollout", "restart", "deployment/diag-target")
    kubectl.ok("rollout", "status", "deployment/diag-target", "--timeout=90s", timeout=100)


def teardown(kubectl: Kubectl) -> None:
    kubectl.ok("delete", "namespace", NAMESPACE, "--ignore-not-found", "--timeout=120s", timeout=130)


def job_manifest(config_map: str = CHECKS) -> dict:
    job = yaml.safe_load((ROOT / "jobs" / "net-diag-once.yaml").read_text(encoding="utf-8"))
    job = copy.deepcopy(job)
    for volume in job["spec"]["template"]["spec"]["volumes"]:
        if volume["name"] == "checks":
            volume["configMap"]["name"] = config_map
    return job


def start(kubectl: Kubectl, config_map: str = CHECKS) -> str:
    created = kubectl.ok("create", "-f", "-", "-o", "json", stdin=json.dumps(job_manifest(config_map)))
    return json.loads(created)["metadata"]["name"]


def wait(kubectl: Kubectl, name: str, seconds: float = 130) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        status = json.loads(kubectl.ok("get", "job", name, "-o", "json")).get("status", {})
        if any(c["type"] in ("Complete", "Failed") and c["status"] == "True" for c in status.get("conditions", [])):
            return
        time.sleep(1)
    raise OpsError(f"job {name} did not finish within {seconds:g} seconds")


def exit_code(kubectl: Kubectl, name: str) -> int:
    """Return the container's exit code. A pod killed by the deadline has none."""
    pods = json.loads(kubectl.ok("get", "pods", "-l", f"job-name={name}", "-o", "json"))["items"]
    for pod in pods:
        for container in pod["status"].get("containerStatuses", []):
            ended = container["state"].get("terminated")
            if ended:
                return ended["exitCode"]
    raise OpsError(f"job {name} has no finished container")


def logs(kubectl: Kubectl, name: str) -> str:
    return kubectl.ok("logs", f"job/{name}")


def finish(kubectl: Kubectl, name: str) -> tuple[int, str]:
    wait(kubectl, name)
    return exit_code(kubectl, name), logs(kubectl, name)


def delete(kubectl: Kubectl, name: str) -> None:
    kubectl.ok("delete", "job", name, "--ignore-not-found")
