"""Behavior tests for HTTP checking, SSRF policy, and history persistence."""

import ssl
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address

import httpx
import pytest
from conftest import DatabaseHarness
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from url_monitor.models import CheckResult, CheckStatus, ErrorType
from url_monitor.services import checks

HTTPHandler = Callable[[httpx.Request], httpx.Response]


def create_monitor(client: TestClient, url: str = "https://example.com") -> int:
    response = client.post(
        "/api/v1/monitors",
        json={"name": "Example", "url": url},
    )
    assert response.status_code == 201
    return response.json()["id"]


def install_http_handler(
    monkeypatch: pytest.MonkeyPatch,
    handler: HTTPHandler,
) -> None:
    def client_factory() -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(handler),
            timeout=5.0,
            follow_redirects=False,
            trust_env=False,
        )

    monkeypatch.setattr(checks, "build_http_client", client_factory)


@pytest.mark.parametrize(
    ("status_code", "expected_status"),
    [
        (204, "UP"),
        (302, "UP"),
        (404, "DOWN"),
        (503, "DOWN"),
    ],
)
def test_http_status_classification_and_no_redirect_following(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    expected_status: str,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        headers = {"location": "http://127.0.0.1/private"} if status_code == 302 else {}
        return httpx.Response(status_code, headers=headers)

    install_http_handler(monkeypatch, handler)
    monitor_id = create_monitor(client)

    response = client.post(f"/api/v1/monitors/{monitor_id}/checks")

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == expected_status
    assert result["status_code"] == status_code
    assert result["error_type"] is None
    assert result["latency_ms"] >= 0
    assert len(requests) == 1
    assert requests[0].method == "GET"


@pytest.mark.parametrize(
    ("failure", "expected_error"),
    [
        ("timeout", "TIMEOUT"),
        ("connection", "CONNECTION_ERROR"),
        ("tls", "TLS_ERROR"),
        ("network", "NETWORK_ERROR"),
    ],
)
def test_operational_failures_are_persisted_as_down(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    expected_error: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if failure == "connection":
            raise httpx.ConnectError("refused", request=request)
        if failure == "tls":
            certificate_error = ssl.SSLCertVerificationError(
                1,
                "certificate verification failed",
            )
            raise httpx.ConnectError(
                "TLS failed", request=request
            ) from certificate_error
        raise httpx.ReadError("read failed", request=request)

    install_http_handler(monkeypatch, handler)
    monitor_id = create_monitor(client)

    response = client.post(f"/api/v1/monitors/{monitor_id}/checks")

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "DOWN"
    assert result["status_code"] is None
    assert result["error_type"] == expected_error
    assert result["latency_ms"] >= 0
    assert client.get(f"/api/v1/monitors/{monitor_id}/checks").json() == [result]


def test_dns_failure_is_an_operational_result(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def dns_failure(_host: str, _port: int) -> tuple[()]:
        raise checks.DNSResolutionError

    def unexpected_client() -> httpx.Client:
        raise AssertionError("HTTP must not run after DNS failure")

    monkeypatch.setattr(checks, "resolve_addresses", dns_failure)
    monkeypatch.setattr(checks, "build_http_client", unexpected_client)
    monitor_id = create_monitor(client, "https://does-not-resolve.invalid")

    response = client.post(f"/api/v1/monitors/{monitor_id}/checks")

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "DOWN"
    assert result["status_code"] is None
    assert result["error_type"] == "DNS_ERROR"
    assert result["latency_ms"] >= 0


@pytest.mark.parametrize(
    "addresses",
    [
        ("127.0.0.1",),
        ("93.184.216.34", "10.0.0.1"),
    ],
)
def test_non_public_or_mixed_dns_is_blocked_without_persistence(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    addresses: tuple[str, ...],
) -> None:
    monkeypatch.setattr(
        checks,
        "resolve_addresses",
        lambda _host, _port: tuple(ip_address(value) for value in addresses),
    )
    monkeypatch.setattr(
        checks,
        "build_http_client",
        lambda: (_ for _ in ()).throw(AssertionError("HTTP must not run")),
    )
    monitor_id = create_monitor(client)

    response = client.post(f"/api/v1/monitors/{monitor_id}/checks")

    assert response.status_code == 422
    assert client.get(f"/api/v1/monitors/{monitor_id}/checks").json() == []


def test_missing_monitor_check_and_history_return_404(client: TestClient) -> None:
    assert client.post("/api/v1/monitors/999/checks").status_code == 404
    assert client.get("/api/v1/monitors/999/checks").status_code == 404


def test_check_is_persisted_in_file_based_sqlite(
    client: TestClient,
    database: DatabaseHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_http_handler(
        monkeypatch,
        lambda _request: httpx.Response(200, content=b"body is not persisted"),
    )
    monitor_id = create_monitor(client)

    response = client.post(f"/api/v1/monitors/{monitor_id}/checks")
    result_id = response.json()["id"]

    assert database.path.is_file()
    with database.sessions() as session:
        persisted = session.get(CheckResult, result_id)
        assert persisted is not None
        assert persisted.monitor_id == monitor_id
        assert persisted.status is CheckStatus.UP
        assert persisted.status_code == 200


def test_history_is_ordered_by_checked_at_desc(
    client: TestClient,
    database: DatabaseHarness,
) -> None:
    monitor_id = create_monitor(client)
    now = datetime.now(UTC)
    with database.sessions.begin() as session:
        older = CheckResult(
            monitor_id=monitor_id,
            status=CheckStatus.DOWN,
            status_code=500,
            latency_ms=20,
            checked_at=now - timedelta(minutes=1),
        )
        newer = CheckResult(
            monitor_id=monitor_id,
            status=CheckStatus.UP,
            status_code=200,
            latency_ms=10,
            checked_at=now,
        )
        session.add_all([older, newer])

    response = client.get(f"/api/v1/monitors/{monitor_id}/checks")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [newer.id, older.id]


def test_deleting_monitor_cascades_check_results(
    client: TestClient,
    database: DatabaseHarness,
) -> None:
    monitor_id = create_monitor(client)
    with database.sessions.begin() as session:
        session.add(
            CheckResult(
                monitor_id=monitor_id,
                status=CheckStatus.DOWN,
                status_code=None,
                latency_ms=0,
                error_type=ErrorType.TIMEOUT,
            )
        )

    assert client.delete(f"/api/v1/monitors/{monitor_id}").status_code == 204
    with database.sessions() as session:
        count = session.scalar(select(func.count()).select_from(CheckResult))
        assert count == 0
