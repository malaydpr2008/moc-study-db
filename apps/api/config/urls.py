"""Root URL configuration exposing /api/*, /api/schema, /docs, and /admin/."""
from __future__ import annotations

from django.contrib import admin
from django.http import HttpRequest, HttpResponse
from django.urls import path

from core.api import api


def root_docs_view(request: HttpRequest) -> HttpResponse:
    return api.docs.render_page(request, api)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("docs", root_docs_view, name="openapi-docs"),
    path("docs/", root_docs_view, name="openapi-docs-slash"),
    path("api/", api.urls),
]
