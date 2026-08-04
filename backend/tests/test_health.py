"""Tests for the health endpoint."""

from fastapi.testclient import TestClient


def test_health_returns_healthy(client: TestClient) -> None:
    """GET /health should return a healthy status."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
