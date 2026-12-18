"""Tests for RFC 7807 Problem Details, public edge caching + ETag 304, and /api/studio no-store."""
from __future__ import annotations

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from core.caching import EdgeCachingMiddleware, PUBLIC_READ_CACHE_CONTROL, STUDIO_CACHE_CONTROL


@pytest.mark.django_db
def test_public_v1_endpoint_emits_edge_cache_headers_and_304(api_client):
    first = api_client.get("/api/v1/tags")
    assert first.status_code == 200
    assert first["Cache-Control"] == PUBLIC_READ_CACHE_CONTROL
    assert "ETag" in first
    etag = first["ETag"]
    assert etag.startswith('"') and etag.endswith('"')

    second = api_client.get("/api/v1/tags", HTTP_IF_NONE_MATCH=etag)
    assert second.status_code == 304
    assert second["ETag"] == etag
    assert second["Cache-Control"] == PUBLIC_READ_CACHE_CONTROL


def test_studio_routes_emit_private_no_store_without_etag():
    factory = RequestFactory()
    request = factory.get("/api/studio/ping")

    def dummy_view(_req):
        resp = HttpResponse(b'{"ok": true}', content_type="application/json")
        resp["ETag"] = '"should-be-stripped"'
        return resp

    middleware = EdgeCachingMiddleware(dummy_view)
    response = middleware(request)

    assert response.status_code == 200
    assert response["Cache-Control"] == STUDIO_CACHE_CONTROL
    assert "ETag" not in response


@pytest.mark.django_db
def test_validation_error_returns_rfc_7807_problem_json(api_client):
    resp = api_client.get("/api/v1/taxonomy?kind=not_a_real_kind")
    assert resp.status_code == 422
    assert resp["Content-Type"].startswith("application/problem+json")

    body = resp.json()
    assert body["status"] == 422
    assert body["title"] == "Unprocessable Entity"
    assert "detail" in body
    assert body["instance"] == "/api/v1/taxonomy"
    assert isinstance(body.get("errors"), list) and len(body["errors"]) >= 1
