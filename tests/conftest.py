"""Shared fixtures backed by migrated, file-based SQLite databases."""

from collections.abc import Iterator
from dataclasses import dataclass
from ipaddress import ip_address
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from url_monitor.database import build_engine, get_session
from url_monitor.main import app
from url_monitor.services import checks

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True, slots=True)
class DatabaseHarness:
    """Handle to a temporary migrated SQLite database."""

    sessions: sessionmaker[Session]
    path: Path


@pytest.fixture(autouse=True)
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep checks deterministic and independent from external DNS."""
    monkeypatch.setattr(
        checks,
        "resolve_addresses",
        lambda _host, _port: (ip_address("93.184.216.34"),),
    )


@pytest.fixture
def database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[DatabaseHarness]:
    database_path = tmp_path / "url-monitor-test.sqlite"
    database_url = f"sqlite:///{database_path}"
    monkeypatch.setenv("URL_MONITOR_DATABASE_URL", database_url)

    alembic_config = Config(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(alembic_config, "head")

    test_engine = build_engine(database_url)
    test_sessions = sessionmaker(
        bind=test_engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )

    def override_session() -> Iterator[Session]:
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        yield DatabaseHarness(sessions=test_sessions, path=database_path)
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


@pytest.fixture
def client(database: DatabaseHarness) -> Iterator[TestClient]:
    assert database.path.exists()
    with TestClient(app) as test_client:
        yield test_client
