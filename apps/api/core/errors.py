"""RFC 7807 Problem Details helpers and centralized Django Ninja exception handlers."""
from __future__ import annotations

from http import HTTPStatus
from typing import Any

from django.http import Http404, HttpRequest, JsonResponse
from ninja import NinjaAPI, Schema
from ninja.errors import HttpError, ValidationError


class ProblemDetail(Schema):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str | None = None
    errors: list[dict[str, Any]] | None = None


def problem_response(
    request: HttpRequest,
    *,
    status: int,
    detail: str,
    title: str | None = None,
    problem_type: str = "about:blank",
    errors: list[dict[str, Any]] | None = None,
) -> JsonResponse:
    if title is None:
        try:
            title = HTTPStatus(status).phrase
        except ValueError:
            title = "Error"

    payload: dict[str, Any] = {
        "type": problem_type,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.path,
    }
    if errors is not None:
        payload["errors"] = errors

    return JsonResponse(
        payload,
        status=status,
        content_type="application/problem+json",
    )


def register_exception_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(ValidationError)
    def handle_validation_error(request: HttpRequest, exc: ValidationError) -> JsonResponse:
        return problem_response(
            request,
            status=422,
            title="Unprocessable Entity",
            detail="Request validation failed.",
            problem_type="https://moc-study-db.local/problems/validation-error",
            errors=list(exc.errors),
        )

    @api.exception_handler(HttpError)
    def handle_http_error(request: HttpRequest, exc: HttpError) -> JsonResponse:
        return problem_response(
            request,
            status=exc.status_code,
            detail=str(exc.message),
            problem_type="https://moc-study-db.local/problems/http-error",
        )

    @api.exception_handler(Http404)
    def handle_404(request: HttpRequest, exc: Http404) -> JsonResponse:
        return problem_response(
            request,
            status=404,
            title="Not Found",
            detail=str(exc) or "Requested resource was not found.",
            problem_type="https://moc-study-db.local/problems/not-found",
        )

    @api.exception_handler(Exception)
    def handle_unexpected(request: HttpRequest, exc: Exception) -> JsonResponse:
        return problem_response(
            request,
            status=500,
            title="Internal Server Error",
            detail="An unexpected server error occurred.",
            problem_type="https://moc-study-db.local/problems/internal-error",
        )
