"""Automated tests for /api/health, /api/schema (OpenAPI 3.1), and /docs."""
from __future__ import annotations

from unittest.mock import patch

import pytest


@pytest.mark.django_db
def test_health_endpoint_ok(api_client):
    response = api_client.get("/api/health")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"

    data = response.json()
    assert data["status"] == "ok"
    assert data["checks"]["database"] == "ok"
    assert data["checks"]["redis"] == "ok"
    assert data["checks"]["extensions"] == {
        "pg_trgm": True,
        "unaccent": True,
        "vector": True,
    }


@pytest.mark.django_db
def test_health_endpoint_degraded_when_redis_fails(api_client):
    with patch("core.api._check_redis", return_value="error"):
        response = api_client.get("/api/health")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["redis"] == "error"


@pytest.mark.django_db
def test_health_endpoint_degraded_when_database_fails(api_client):
    with patch(
        "core.api._check_database_and_extensions",
        return_value=("error", {"pg_trgm": False, "unaccent": False, "vector": False}),
    ):
        response = api_client.get("/api/health")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["database"] == "error"


@pytest.mark.django_db
def test_openapi_schema_3_1_and_docs(api_client):
    schema_resp = api_client.get("/api/schema")
    assert schema_resp.status_code == 200
    schema = schema_resp.json()
    assert schema["openapi"].startswith("3.1")
    assert "/api/health" in schema["paths"]
    assert "/api/v1/taxonomy" in schema["paths"]
    assert "/api/v1/tags" in schema["paths"]

    docs_resp = api_client.get("/docs")
    assert docs_resp.status_code == 200
    assert b"/api/schema" in docs_resp.content
