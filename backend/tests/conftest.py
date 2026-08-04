"""Shared pytest fixtures for CardVault API tests."""

from collections.abc import Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import card as _card_model  # noqa: F401
from app.models import card_set as _card_set_model  # noqa: F401
from app.models import catalog as _catalog_model  # noqa: F401
from app.models import checklist_link as _checklist_link_model  # noqa: F401
from app.models import collection as _collection_model  # noqa: F401
from app.models import checklist_group as _checklist_group_model  # noqa: F401
from app.models import checklist_variant as _checklist_variant_model  # noqa: F401
from app.models import integration as _integration_model  # noqa: F401
from app.models import parallel_definition as _parallel_definition_model  # noqa: F401
from app.models import provider_infra as _provider_infra_model  # noqa: F401


class _BlockedHttpxClient:
    """Fail closed if a test accidentally tries to open a live HTTP client."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError(
            "Live HTTP is disabled in the backend test suite. "
            "Mock httpx.Client (see CardSight tests) before making requests."
        )


@pytest.fixture(autouse=True)
def isolate_external_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[None, None, None]:
    """Keep tests deterministic regardless of backend/.env CardSight credentials.

    CardSight-specific tests re-enable a fake key via their own fixtures/monkeypatch
    and mock httpx.Client so no real outbound calls occur.
    """
    # Empty string overrides values loaded from env_file=.env.
    monkeypatch.setenv("CARDSIGHT_API_KEY", "")
    monkeypatch.setattr(httpx, "Client", _BlockedHttpxClient)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session per test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        # Disable FKs so drop order is not constrained by self-refs / card FKs.
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            Base.metadata.drop_all(bind=conn)
            conn.execute(text("PRAGMA foreign_keys=ON"))
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a TestClient wired to the per-test database session."""

    def override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def sample_card_payload() -> dict[str, Any]:
    """Return a valid card create payload for baseball."""
    return {
        "sport": "baseball",
        "player_name": "Mike Trout",
        "year": 2011,
        "manufacturer": "Topps",
        "set_name": "Update",
        "card_number": "US175",
        "team": "Los Angeles Angels",
        "parallel": None,
        "quantity": 1,
        "rookie_card": True,
        "autograph": False,
        "memorabilia": False,
        "serial_number": None,
        "serial_total": None,
        "condition": "Near Mint",
        "grading_company": None,
        "grade": None,
        "purchase_price": "120.00",
        "estimated_value": "350.00",
        "storage_location": "Binder A",
        "notes": "Rookie debut",
        "image_url": None,
        "collection_id": None,
    }
