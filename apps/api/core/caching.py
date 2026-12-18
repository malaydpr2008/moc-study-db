"""Edge-caching headers (Cloudflare + strong ETag) and Studio no-store middleware."""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from django.core.cache import caches
from django.http import HttpRequest, HttpResponse

PUBLIC_READ_CACHE_CONTROL = (
    "public, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=604800"
)
SEARCH_CACHE_CONTROL = "public, s-maxage=300, stale-while-revalidate=3600, stale-if-error=604800"
STUDIO_CACHE_CONTROL = "private, no-store"
HEALTH_CACHE_CONTROL = "no-store"

SEARCH_GEN_CACHE_KEY = "search:gen"


def get_search_cache_generation() -> int:
    """Return the monotonic public search cache generation counter (defaults to 1)."""
    try:
        cache = caches["default"]
        val = cache.get(SEARCH_GEN_CACHE_KEY)
        if val is None:
            cache.set(SEARCH_GEN_CACHE_KEY, 1, timeout=None)
            return 1
        return int(val)
    except Exception:
        return 1


def bump_search_cache_generation() -> int:
    """Atomically increment the public search cache generation to bust stale results."""
    try:
        cache = caches["default"]
        try:
            return int(cache.incr(SEARCH_GEN_CACHE_KEY))
        except ValueError:
            cache.set(SEARCH_GEN_CACHE_KEY, 2, timeout=None)
            return 2
    except Exception:
        return 1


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
