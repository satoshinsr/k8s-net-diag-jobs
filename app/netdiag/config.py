"""Read and validate the list of checks."""

from __future__ import annotations

import json
from pathlib import Path

COMMON = {"name", "type", "host", "expect", "timeout"}
EXTRA = {
    "dns": set(),
    "tcp": {"port"},
    "http": {"port", "path", "status"},
    "tls": {"port", "ca_file", "warn_days", "fail_days"},
}
DEFAULTS = {
    "dns": {},
    "tcp": {},
    "http": {"path": "/", "status": 200},
    "tls": {"port": 443, "ca_file": None, "warn_days": 30, "fail_days": 7},
}


class ConfigError(ValueError):
    """The check list is missing or malformed."""


def whole(value, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def parse_check(raw, number: int) -> dict:
    where = f"check {number}"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} is not an object")
    kind = raw.get("type")
    if kind not in EXTRA:
        raise ConfigError(f"{where}: type must be one of {', '.join(EXTRA)}")
    unknown = sorted(raw.keys() - COMMON - EXTRA[kind])
    if unknown:
        raise ConfigError(f"{where}: unknown field {unknown[0]}")
    check = {"expect": "ok", "timeout": 5, **DEFAULTS[kind], **raw}
    for field in ("name", "host"):
        if not isinstance(check.get(field), str) or not check[field].strip():
            raise ConfigError(f"{where}: {field} is missing")
    if check["expect"] not in ("ok", "fail"):
        raise ConfigError(f"{where}: expect must be ok or fail")
    if not whole(check["timeout"], 1, 30):
        raise ConfigError(f"{where}: timeout must be a whole number from 1 to 30")
    if kind != "dns" and not whole(check.get("port"), 1, 65535):
        raise ConfigError(f"{where}: port must be a whole number from 1 to 65535")
    if kind == "http" and not (whole(check["status"], 100, 599) and str(check["path"]).startswith("/")):
        raise ConfigError(f"{where}: status or path is not valid")
    if kind == "tls":
        if not (whole(check["warn_days"], 0, 3650) and whole(check["fail_days"], 0, check["warn_days"])):
            raise ConfigError(f"{where}: needs 0 <= fail_days <= warn_days")
    return check


def load(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read the check list: {exc.strerror}") from None
    except ValueError as exc:
        raise ConfigError(f"the check list is not valid JSON: {exc}") from None
    raw = data.get("checks") if isinstance(data, dict) else None
    if not isinstance(raw, list) or not raw:
        raise ConfigError("the check list needs a non-empty 'checks' array")
    checks = [parse_check(item, number) for number, item in enumerate(raw, start=1)]
    names = [check["name"] for check in checks]
    if len(set(names)) != len(names):
        raise ConfigError("check names must be unique")
    return checks
