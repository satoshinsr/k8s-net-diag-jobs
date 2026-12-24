import json

import pytest

from netdiag.config import ConfigError, load, parse_check

GOOD = {"name": "a", "type": "tcp", "host": "svc", "port": 80}


def test_defaults():
    check = parse_check({"name": "a", "type": "tls", "host": "svc"}, 1)
    assert (check["port"], check["warn_days"], check["fail_days"], check["timeout"], check["expect"]) == (443, 30, 7, 5, "ok")


@pytest.mark.parametrize("change, message", [
    ({"type": "icmp"}, "type must be"), ({"port": "80"}, "port"), ({"port": True}, "port"), ({"port": 0}, "port"),
    ({"host": ""}, "host is missing"), ({"name": None}, "name is missing"), ({"expect": "maybe"}, "expect"),
    ({"timeout": 0}, "timeout"), ({"colour": "red"}, "unknown field colour"),
    ({"type": "http", "path": "x"}, "path"), ({"type": "http", "status": 99}, "status"),
    ({"type": "tls", "warn_days": 5, "fail_days": 6}, "fail_days"),
])
def test_bad_checks(change, message):
    with pytest.raises(ConfigError, match=message):
        parse_check({**GOOD, **change}, 1)


@pytest.mark.parametrize("text, message", [
    ("{", "valid JSON"), ("[]", "non-empty"), ('{"checks": []}', "non-empty"), ('{"checks": [1]}', "not an object"),
    (json.dumps({"checks": [GOOD, GOOD]}), "unique"),
])
def test_bad_files(tmp_path, text, message):
    path = tmp_path / "checks.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load(path)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load(tmp_path / "absent.json")
