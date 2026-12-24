"""Checks against servers on the loopback address. Certificates are made for each run."""

import ipaddress
import socket
import ssl
import threading
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from netdiag import checks
from netdiag.config import parse_check
from netdiag.target import Handler

NOW = datetime.now(timezone.utc)


def make_certificate(folder, days, start_days=-400, name="127.0.0.1"):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "lab test")])
    certificate = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(NOW + timedelta(days=start_days)).not_valid_after(NOW + timedelta(days=days, hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(name))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = folder / "server.crt", folder / "server.key"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return certificate, cert_path, key_path


@pytest.fixture
def web():
    servers = []

    def start(cert=None, key=None):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.handle_error = lambda *_: None
        if cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server.server_address[1]

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def closed_port():
    """A port that is bound but not listening, so nothing else can take it during the test."""
    with socket.socket() as holder:
        holder.bind(("127.0.0.1", 0))
        yield holder.getsockname()[1]


def run(**fields):
    return checks.run_check(parse_check({"name": "x", "host": "127.0.0.1", "timeout": 3, **fields}, 1))


def test_tcp_open(web):
    result = run(type="tcp", port=web())
    assert (result["status"], result["detail"]) == ("pass", "connected")


def test_tcp_closed(closed_port):
    assert run(type="tcp", port=closed_port)["status"] == "fail"


def test_expected_failure_is_a_pass(closed_port, web):
    assert run(type="tcp", port=closed_port, expect="fail")["status"] == "pass"
    assert run(type="tcp", port=web(), expect="fail")["status"] == "fail"


def test_http_status(web):
    port = web()
    assert run(type="http", port=port)["status"] == "pass"
    result = run(type="http", port=port, status=404)
    assert (result["status"], result["detail"]) == ("fail", "HTTP 200, expected 404")


def test_http_against_something_that_is_not_http():
    with socket.create_server(("127.0.0.1", 0)) as server:
        def answer():
            connection, _ = server.accept()
            with connection:
                connection.recv(1024)
                connection.sendall(b"nonsense\r\n\r\n")
        threading.Thread(target=answer, daemon=True).start()
        assert run(type="http", port=server.getsockname()[1])["status"] == "fail"


def test_dns(monkeypatch):
    monkeypatch.setattr(checks.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("192.0.2.7", 0))] * 2)
    assert run(type="dns")["detail"] == "resolved to 192.0.2.7"

    def missing(*_, **__):
        raise socket.gaierror(-2, "Name or service not known")
    monkeypatch.setattr(checks.socket, "getaddrinfo", missing)
    assert run(type="dns")["detail"] == "name did not resolve"


@pytest.mark.parametrize("days, status", [(200, "pass"), (20, "warn"), (3, "fail")])
def test_tls_expiry_thresholds(tmp_path, web, days, status):
    _, cert, key = make_certificate(tmp_path, days)
    result = run(type="tls", port=web(cert, key), ca_file=str(cert))
    assert result["status"] == status
    assert f"{days} days left" in result["detail"]


def test_tls_expired_still_reports_the_date(tmp_path, web):
    _, cert, key = make_certificate(tmp_path, -10)
    result = run(type="tls", port=web(cert, key), ca_file=str(cert))
    assert result["status"] == "fail"
    assert "expired" in result["detail"] and "-10 days left" in result["detail"]


def test_tls_unknown_issuer(tmp_path, web):
    _, cert, key = make_certificate(tmp_path, 200)
    result = run(type="tls", port=web(cert, key))
    assert result["status"] == "fail" and "not trusted" in result["detail"]


def test_tls_wrong_name(tmp_path, web):
    _, cert, key = make_certificate(tmp_path, 200, name="192.0.2.1")
    result = run(type="tls", port=web(cert, key), ca_file=str(cert))
    assert result["status"] == "fail" and "not trusted" in result["detail"]


def test_tls_against_plain_http(web):
    assert run(type="tls", port=web())["status"] == "fail"


@pytest.mark.parametrize("days", [100, 365 * 30])
def test_not_after_matches_cryptography(tmp_path, days):
    """Dates before 2050 use UTCTime and later ones use GeneralizedTime."""
    certificate, _, _ = make_certificate(tmp_path, days)
    der = certificate.public_bytes(serialization.Encoding.DER)
    assert checks.not_after(der) == certificate.not_valid_after_utc
