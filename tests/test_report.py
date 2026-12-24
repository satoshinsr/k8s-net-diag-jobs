import json

import pytest

from netdiag import __main__ as program
from netdiag import report
from netdiag.sanitise import Sanitiser

RESULT = {"name": "a|b", "type": "tcp", "target": "10.0.0.5:80", "status": "pass", "detail": "ok", "ms": 1}


@pytest.mark.parametrize("text, expected", [
    ("resolved to 10.96.0.1", "resolved to <ip-1>"),
    ("10.0.0.5:8080 and 10.0.0.6, 10.0.0.5", "<ip-1>:8080 and <ip-2>, <ip-1>"),
    ("fd00:10:96::1", "<ip-1>"), ("fe80::1", "<ip-1>"),
    ("127.0.0.1 and ::1", "127.0.0.1 and ::1"), ("192.0.2.7 2001:db8::1", "192.0.2.7 2001:db8::1"),
    ("mail user@corp.internal now", "mail <email> now"),
    ("intranet.corp.internal:443", "<host-1>:443"),
    ("kubernetes.default.svc:443 diag-target.net-diag.svc.cluster.local", "kubernetes.default.svc:443 diag-target.net-diag.svc.cluster.local"),
    ("www.example.com diag-target:8080", "www.example.com diag-target:8080"),
    (r"C:\Users\someone\notes", r"<home>\notes"), ("/home/someone/ca", "<home>/ca"),
    ("expires 2027-01-02, 364 days left", "expires 2027-01-02, 364 days left"),
    ("at 12:30:45", "at 12:30:45"), ("HTTP 200, expected 200", "HTTP 200, expected 200"),
])
def test_sanitiser(text, expected):
    assert Sanitiser().text(text) == expected


def test_file_names_are_over_redacted():
    """A file name looks like a host name. Hiding too much is the safer mistake."""
    assert Sanitiser().text("/home/someone/ca.crt") == "<home>/<host-1>"


def test_build_and_markdown():
    built = report.build([RESULT, {**RESULT, "status": "fail"}])
    assert built["summary"] == {"pass": 1, "warn": 0, "fail": 1}
    text = report.markdown(built)
    assert "10.0.0.5" not in text and "a\\|b" in text and "&lt;ip-1>:80" in text


@pytest.mark.parametrize("status, code", [("pass", 0), ("warn", 0), ("fail", 1)])
def test_exit_codes(monkeypatch, tmp_path, capsys, status, code):
    path = tmp_path / "checks.json"
    path.write_text(json.dumps({"checks": [{"name": "a", "type": "dns", "host": "svc"}]}), encoding="utf-8")
    monkeypatch.setattr(program, "run_check", lambda check: {**RESULT, "status": status})
    assert program.main([str(path)]) == code
    assert json.loads(capsys.readouterr().out)["summary"][status] == 1


def test_unusable_list_exits_with_2(tmp_path, capsys):
    assert program.main([str(tmp_path / "absent.json")]) == 2
    assert "configuration error" in capsys.readouterr().err
