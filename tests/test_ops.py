"""Job handling, run against a stand-in for kubectl."""

import json
import subprocess

import pytest

from diagops import cli, jobs, kube, smoke
from diagops.kube import OpsError

REPORT = {"generated": "2026-01-01T00:00:00Z", "summary": {"pass": 1, "warn": 0, "fail": 0}, "checks": []}


class FakeCluster:
    def __init__(self, codes=(0,), output=json.dumps(REPORT), finished=True, fires=True):
        self.codes, self.output, self.finished, self.fires = list(codes), output, finished, fires
        self.schedule = "*/15 * * * *"
        self.jobs = []
        self.calls = []

    def ok(self, *args, stdin=None, timeout=60):
        self.calls.append(args)
        if args[0] == "create":
            self.jobs.append(f"job-{len(self.jobs)}")
            return json.dumps({"metadata": {"name": self.jobs[-1]}})
        if args[:2] == ("get", "job"):
            return json.dumps({"status": {"conditions": [{"type": "Complete", "status": str(self.finished)}]}})
        if args[:2] == ("get", "pods"):
            state = {"terminated": {"exitCode": self.codes.pop(0)}} if self.codes else {"waiting": {}}
            return json.dumps({"items": [{"status": {"containerStatuses": [{"state": state}]}}]})
        if args[:2] == ("get", "cronjob"):
            return json.dumps({"spec": {"schedule": self.schedule}})
        if args[:2] == ("get", "jobs"):
            fired = self.schedule == "* * * * *" and self.fires
            item = {"metadata": {"name": "net-diag-1", "ownerReferences": [{"kind": "CronJob"}]}}
            return json.dumps({"items": [item] if fired else []})
        if args[0] == "patch":
            self.schedule = json.loads(args[-1])["spec"]["schedule"]
        return self.output if args[0] == "logs" else ""


@pytest.fixture(autouse=True)
def fast_clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(jobs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(jobs.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))


@pytest.mark.parametrize("code", [0, 1])
def test_run_returns_the_job_exit_code(tmp_path, capsys, code):
    cluster = FakeCluster([code])
    assert cli.run_once(cluster, tmp_path / "reports") == code
    assert json.loads((tmp_path / "reports/report.json").read_text(encoding="utf-8")) == REPORT
    assert (tmp_path / "reports/report.md").read_text(encoding="utf-8") == capsys.readouterr().out
    assert ("delete", "job", "job-0", "--ignore-not-found") in cluster.calls


@pytest.mark.parametrize("cluster, message", [
    (FakeCluster([2], "configuration error"), "code 2"), (FakeCluster([0], "not json"), "JSON report"),
    (FakeCluster([]), "no finished container"), (FakeCluster(finished=False), "did not finish"),
])
def test_run_problems(cluster, message):
    with pytest.raises(OpsError, match=message):
        cli.run_once(cluster, None)
    assert cluster.calls[-1][:2] == ("delete", "job")


def test_smoke_exit_code_checks():
    assert [ok for _, ok, _ in smoke.check_exit_codes(FakeCluster([0, 1, 2]))] == [True, True, True]
    assert [ok for _, ok, _ in smoke.check_exit_codes(FakeCluster([0, 0, 0]))] == [True, False, False]


@pytest.mark.parametrize("fires", [True, False])
def test_schedule_is_always_restored(fires):
    cluster = FakeCluster([0], fires=fires)
    assert smoke.check_schedule(cluster)[1] is fires
    assert cluster.schedule == "*/15 * * * *"


def test_job_can_use_another_check_list():
    volumes = jobs.job_manifest("other")["spec"]["template"]["spec"]["volumes"]
    assert [v["configMap"]["name"] for v in volumes] == ["other", "kube-root-ca.crt"]


def test_context_is_always_passed(monkeypatch):
    seen = []
    monkeypatch.setattr(kube.subprocess, "run", lambda c, **k: seen.append(c) or subprocess.CompletedProcess(c, 0, "", ""))
    assert cli.main(["--cluster", "demo", "teardown"]) == 0
    assert seen[0][:5] == ["kubectl", "--context", "kind-demo", "--namespace", "net-diag"]


def test_errors_exit_with_2(monkeypatch, capsys):
    monkeypatch.setattr(kube.subprocess, "run", lambda c, **k: subprocess.CompletedProcess(c, 1, "", "refused"))
    assert cli.main(["deploy"]) == 2
    assert "refused" in capsys.readouterr().err
