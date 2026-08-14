"""Behavior tests for monitor registration and lifecycle."""

import pytest
from fastapi.testclient import TestClient


def test_monitor_crud(client: TestClient) -> None:
    created = client.post(
        "/api/v1/monitors",
        json={"name": "  Example  ", "url": "HTTPS://EXAMPLE.COM/status"},
    )

    assert created.status_code == 201
    monitor = created.json()
    assert monitor["name"] == "Example"
    assert monitor["url"] == "https://example.com/status"
    assert monitor["created_at"].endswith(("Z", "+00:00"))

    listed = client.get("/api/v1/monitors")
    assert listed.status_code == 200
    assert listed.json() == [monitor]

    fetched = client.get(f"/api/v1/monitors/{monitor['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == monitor

    deleted = client.delete(f"/api/v1/monitors/{monitor['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(f"/api/v1/monitors/{monitor['id']}").status_code == 404


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_monitor_not_found(client: TestClient, method: str) -> None:
    response = client.request(method, "/api/v1/monitors/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Monitor not found"}


@pytest.mark.parametrize(
    "url",
    [
        "not a url",
        "http:///missing-host",
        "ftp://example.com",
        "http://user:secret@example.com",
        "http://@example.com",
        "http://localhost",
        "http://api.localhost",
        "http://127.0.0.1",
        "http://10.0.0.1",
        "http://169.254.1.1",
        "http://[::1]",
    ],
)
def test_invalid_monitor_urls_are_rejected(client: TestClient, url: str) -> None:
    response = client.post(
        "/api/v1/monitors",
        json={"name": "Invalid", "url": url},
    )

    assert response.status_code == 422
    assert client.get("/api/v1/monitors").json() == []


def test_global_ip_literal_is_accepted(client: TestClient) -> None:
    response = client.post(
        "/api/v1/monitors",
        json={"name": "Public resolver", "url": "https://8.8.8.8/dns"},
    )

    assert response.status_code == 201
    assert response.json()["url"] == "https://8.8.8.8/dns"


def test_registration_does_not_resolve_dns(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_resolution(_host: str, _port: int) -> tuple[()]:
        raise AssertionError("registration attempted DNS resolution")

    monkeypatch.setattr(
        "url_monitor.services.checks.resolve_addresses",
        unexpected_resolution,
    )

    response = client.post(
        "/api/v1/monitors",
        json={"name": "May not resolve", "url": "https://missing.invalid"},
    )

    assert response.status_code == 201


def test_name_has_a_reasonable_limit(client: TestClient) -> None:
    def request(name: str):
        return client.post(
            "/api/v1/monitors",
            json={"name": name, "url": "https://example.com"},
        )

    assert request("").status_code == 422
    assert request("x" * 201).status_code == 422
