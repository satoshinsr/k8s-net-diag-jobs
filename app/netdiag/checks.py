"""The four checks. Each returns (status, detail), with status pass, warn or fail."""

from __future__ import annotations

import http.client
import socket
import ssl
import time
from datetime import datetime, timezone


def check_dns(check: dict) -> tuple[str, str]:
    # getaddrinfo has no timeout of its own. The Job's activeDeadlineSeconds is the backstop.
    answers = socket.getaddrinfo(check["host"], None, type=socket.SOCK_STREAM)
    return "pass", "resolved to " + ", ".join(sorted({a[4][0] for a in answers}))


def check_tcp(check: dict) -> tuple[str, str]:
    with socket.create_connection((check["host"], check["port"]), check["timeout"]):
        return "pass", "connected"


def check_http(check: dict) -> tuple[str, str]:
    connection = http.client.HTTPConnection(check["host"], check["port"], timeout=check["timeout"])
    try:
        connection.request("GET", check["path"])
        status = connection.getresponse().status
    finally:
        connection.close()
    return ("pass" if status == check["status"] else "fail"), f"HTTP {status}, expected {check['status']}"


def der_items(data: bytes) -> list[tuple[int, bytes]]:
    """Split the contents of one DER sequence into (tag, value) pairs."""
    items, i = [], 0
    while i < len(data):
        tag, length, i = data[i], data[i + 1], i + 2
        if length & 0x80:
            size = length & 0x7F
            length, i = int.from_bytes(data[i:i + size], "big"), i + size
        items.append((tag, data[i:i + length]))
        i += length
    return items


def not_after(der: bytes) -> datetime:
    """Read the expiry date from a DER certificate.

    The ssl module only returns decoded fields for a certificate it trusts, and an
    expired one is not trusted. This reads the one field needed for the report.
    """
    certificate = der_items(der)[0][1]
    fields = der_items(der_items(certificate)[0][1])
    if fields[0][0] == 0xA0:  # optional version
        fields = fields[1:]
    tag, value = der_items(fields[3][1])[1]  # serial, algorithm, issuer, validity
    text = value.decode("ascii")
    if tag == 0x17:  # UTCTime has a two-digit year, and 50 to 99 mean 19xx
        text = ("19" if int(text[:2]) >= 50 else "20") + text
    return datetime.strptime(text, "%Y%m%d%H%M%SZ").replace(tzinfo=timezone.utc)


def fetch_certificate(check: dict, context: ssl.SSLContext) -> bytes:
    with socket.create_connection((check["host"], check["port"]), check["timeout"]) as raw:
        with context.wrap_socket(raw, server_hostname=check["host"]) as tls:
            return tls.getpeercert(binary_form=True)


def check_tls(check: dict, now: datetime | None = None) -> tuple[str, str]:
    now = now or datetime.now(timezone.utc)
    problem = None
    try:
        der = fetch_certificate(check, ssl.create_default_context(cafile=check["ca_file"]))
    except ssl.SSLCertVerificationError as exc:
        problem = exc.verify_message
        # Connect again without verification, only to read the date. No data is sent.
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        der = fetch_certificate(check, context)
    expires = not_after(der)
    days = (expires - now).days
    detail = f"expires {expires:%Y-%m-%d}, {days} days left"
    if problem:
        return "fail", f"not trusted: {problem}; {detail}"
    if days < check["fail_days"]:
        return "fail", detail
    return ("warn" if days < check["warn_days"] else "pass"), detail


CHECKS = {"dns": check_dns, "tcp": check_tcp, "http": check_http, "tls": check_tls}


def describe(exc: Exception) -> str:
    if isinstance(exc, socket.gaierror):
        return "name did not resolve"
    if isinstance(exc, TimeoutError):
        return "timed out"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused"
    return f"{type(exc).__name__}: {exc}"


def run_check(check: dict) -> dict:
    started = time.monotonic()
    try:
        status, detail = CHECKS[check["type"]](check)
    except (OSError, http.client.HTTPException) as exc:  # ssl.SSLError is an OSError
        status, detail = "fail", describe(exc)
    if check["expect"] == "fail":
        status = "pass" if status == "fail" else "fail"
        detail += " (failure expected)"
    port = f":{check['port']}" if "port" in check else ""
    return {
        "name": check["name"],
        "type": check["type"],
        "target": check["host"] + port,
        "status": status,
        "detail": detail,
        "ms": round((time.monotonic() - started) * 1000),
    }
