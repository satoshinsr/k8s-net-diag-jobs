from pathlib import Path

import pytest
import yaml

from diagops import jobs
from netdiag import config

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted(p for p in (ROOT / "manifests").glob("*.yaml") if p.name != "kustomization.yaml")
OBJECTS = [doc for path in FILES for doc in yaml.safe_load_all(path.read_text(encoding="utf-8"))]


def get(kind, name):
    return next(o for o in OBJECTS if (o["kind"], o["metadata"]["name"]) == (kind, name))


JOB = jobs.job_manifest()
CRON = get("CronJob", "net-diag")
PODS = {"job": JOB["spec"]["template"], "cronjob": CRON["spec"]["jobTemplate"]["spec"]["template"],
        "target": get("Deployment", "diag-target")["spec"]["template"]}


def test_job_and_cronjob_match():
    assert JOB["spec"] == CRON["spec"]["jobTemplate"]["spec"]


def test_kustomization_lists_every_file():
    data = yaml.safe_load((ROOT / "manifests/kustomization.yaml").read_text(encoding="utf-8"))
    assert data["resources"] == [p.name for p in FILES]
    assert data["namespace"] == JOB["metadata"]["namespace"] == jobs.NAMESPACE


def test_shipped_checks_are_valid(tmp_path):
    path = tmp_path / "checks.json"
    path.write_text(get("ConfigMap", jobs.CHECKS)["data"]["checks.json"], encoding="utf-8")
    assert {c["type"] for c in config.load(path)} == {"dns", "tcp", "http", "tls"}


@pytest.mark.parametrize("name", PODS)
def test_pod_is_locked_down(name):
    spec = PODS[name]["spec"]
    container = spec["containers"][0]
    assert spec["securityContext"]["runAsNonRoot"] is True and spec["automountServiceAccountToken"] is False
    assert container["securityContext"] == {
        "allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}}
    assert container["image"] == jobs.IMAGE and container["imagePullPolicy"] == "Never"
    assert {"requests", "limits"} <= container["resources"].keys()


def test_jobs_cannot_pile_up():
    assert CRON["spec"]["concurrencyPolicy"] == "Forbid"
    assert JOB["spec"]["backoffLimit"] == 0
    assert JOB["spec"]["activeDeadlineSeconds"] <= 300 and JOB["spec"]["ttlSecondsAfterFinished"] > 0


def test_policies():
    assert get("NetworkPolicy", "default-deny-all")["spec"] == {"podSelector": {}, "policyTypes": ["Ingress", "Egress"]}
    egress = get("NetworkPolicy", "net-diag-egress")["spec"]["egress"]
    unrestricted = [rule for rule in egress if "to" not in rule]
    assert [p["port"] for rule in unrestricted for p in rule["ports"]] == [443, 6443]
