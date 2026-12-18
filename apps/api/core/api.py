"""Django Ninja API root, health endpoint, and OpenAPI 3.1 wiring."""

from __future__ import annotations

from django.core.cache import caches
from django.db import connection
from django.http import HttpRequest, JsonResponse
from ninja import NinjaAPI, Schema

from accounts.api import admin_router as studio_admin_router
from accounts.api import auth_router as studio_auth_router
from core.errors import register_exception_handlers
from library.api import router as studio_library_router
from library.public_api import router as public_library_router
from taxonomy.api import router as taxonomy_router

REQUIRED_EXTENSIONS = ("pg_trgm", "unaccent", "vector")


class ExtensionsStatus(Schema):
    pg_trgm: bool
    unaccent: bool
    vector: bool


class HealthChecks(Schema):
    database: str
    extensions: ExtensionsStatus
    redis: str


class HealthResponse(Schema):
    status: str
    checks: HealthChecks


api = NinjaAPI(
    title="MOC Study DB API",
    version="0.1.0",
    description="Standalone Bilingual Knowledge Base & Curated Guided Course API",
    openapi_url="/schema",
    docs_url="/docs",
    urls_namespace="moc-api",
)

register_exception_handlers(api)
api.add_router("/v1", taxonomy_router)
api.add_router("/v1", public_library_router)
api.add_router("/studio", studio_auth_router)
api.add_router("/studio", studio_admin_router)
api.add_router("/studio", studio_library_router)


def _check_database_and_extensions() -> tuple[str, dict[str, bool]]:
    ext_status = {ext: False for ext in REQUIRED_EXTENSIONS}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.execute(
                "SELECT extname FROM pg_extension WHERE extname = ANY(%s)",
                [list(REQUIRED_EXTENSIONS)],
            )
            installed = {row[0] for row in cursor.fetchall()}
        for ext in REQUIRED_EXTENSIONS:
            ext_status[ext] = ext in installed
        return "ok", ext_status
    except Exception:
        return "error", ext_status


def _check_redis() -> str:
    try:
        cache = caches["default"]
        client = cache.client.get_client()
        if client.ping():
            return "ok"
        return "error"
    except Exception:
        return "error"


@api.get("/health", response={200: HealthResponse, 503: HealthResponse}, tags=["System"])
def get_health(request: HttpRequest) -> JsonResponse:
    db_status, extensions = _check_database_and_extensions()
    redis_status = _check_redis()
    all_extensions_ok = all(extensions.values())
    healthy = db_status == "ok" and all_extensions_ok and redis_status == "ok"

    payload = {
        "status": "ok" if healthy else "degraded",
        "checks": {
            "database": db_status,
            "extensions": extensions,
            "redis": redis_status,
        },
    }
    return JsonResponse(payload, status=200 if healthy else 503)
