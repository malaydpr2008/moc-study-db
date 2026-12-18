"""Shared Celery health/ping tasks on default and ocr queues."""
from __future__ import annotations

from celery import shared_task


@shared_task(name="core.tasks.ping_default", queue="default")
def ping_default() -> str:
    return "pong:default"


@shared_task(name="core.tasks.ping_ocr", queue="ocr")
def ping_ocr() -> str:
    return "pong:ocr"
