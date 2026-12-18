"""Celery application with explicit `ocr` and `default` queues."""
from __future__ import annotations

import os
from celery import Celery
from kombu import Exchange, Queue

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("moc_study_db")
app.config_from_object("django.conf:settings", namespace="CELERY")

app.conf.task_queues = (
    Queue("default", Exchange("default"), routing_key="default"),
    Queue("ocr", Exchange("ocr"), routing_key="ocr"),
)
app.conf.task_default_queue = "default"
app.conf.task_default_exchange = "default"
app.conf.task_default_routing_key = "default"
app.conf.task_routes = {
    "ingestion.tasks.extract_*": {"queue": "ocr", "routing_key": "ocr"},
    "core.tasks.ping_ocr": {"queue": "ocr", "routing_key": "ocr"},
}

app.autodiscover_tasks()
