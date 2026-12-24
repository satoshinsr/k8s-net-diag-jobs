"""Build the report and render it as Markdown."""

from __future__ import annotations

from datetime import datetime, timezone

from .sanitise import Sanitiser

STATUSES = ("pass", "warn", "fail")


def build(results: list[dict], now: datetime | None = None) -> dict:
    sanitiser = Sanitiser()
    now = now or datetime.now(timezone.utc)
    return {
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {status: sum(r["status"] == status for r in results) for status in STATUSES},
        "checks": [sanitiser.result(r) for r in results],
    }


def cell(value) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace("\n", " ")


def markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Network diagnostics", "",
        f"Generated {report['generated']}. " + ", ".join(f"{summary[s]} {s}" for s in STATUSES) + ".", "",
        "| Status | Check | Type | Target | Detail | Time |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in report["checks"]:
        values = [r["status"], r["name"], r["type"], r["target"], r["detail"], f"{r['ms']} ms"]
        lines.append("| " + " | ".join(cell(v) for v in values) + " |")
    return "\n".join(lines) + "\n"
