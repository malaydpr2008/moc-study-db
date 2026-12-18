"""Shared Celery health/ping tasks on the default queue."""
from __future__ import annotations

from celery import shared_task


@shared_task(name="core.tasks.ping_default", queue="default")
def ping_default() -> str:
    return "pong:default"
