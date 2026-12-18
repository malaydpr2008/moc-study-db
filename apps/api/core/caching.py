"""Edge-caching headers (Cloudflare + strong ETag) and Studio no-store middleware."""
from __future__ import annotations

import hashlib
from typing import Callable

from django.http import HttpRequest, HttpResponse

PUBLIC_READ_CACHE_CONTROL = (
    "public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800"
)
STUDIO_CACHE_CONTROL = "private, no-store"
HEALTH_CACHE_CONTROL = "no-store"


def compute_strong_etag(content: bytes) -> str:
    digest = hashlib.sha256(content).hexdigest()
    return f'"{digest}"'


class EdgeCachingMiddleware:
    """Applies constitutional caching policy across /api/v1, /api/v2, /api/studio, and /api/health."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        path = request.path

        if path.startswith("/api/studio"):
            response["Cache-Control"] = STUDIO_CACHE_CONTROL
            response.headers.pop("ETag", None)
            return response

        if path == "/api/health" or path.startswith("/api/health/"):
            response["Cache-Control"] = HEALTH_CACHE_CONTROL
            return response

        if (
            request.method in {"GET", "HEAD"}
            and response.status_code == 200
            and (path.startswith("/api/v1/") or path.startswith("/api/v2/"))
        ):
            if "Cache-Control" not in response:
                response["Cache-Control"] = PUBLIC_READ_CACHE_CONTROL

            if not response.streaming:
                etag = response.headers.get("ETag") or compute_strong_etag(response.content)
                response["ETag"] = etag

                if_none_match = request.headers.get("If-None-Match", "")
                client_tags = [tag.strip() for tag in if_none_match.split(",") if tag.strip()]
                if etag in client_tags or "*" in client_tags:
                    not_modified = HttpResponse(status=304)
                    not_modified["ETag"] = etag
                    not_modified["Cache-Control"] = response["Cache-Control"]
                    return not_modified

        return response
