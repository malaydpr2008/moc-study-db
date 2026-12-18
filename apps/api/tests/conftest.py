"""Shared pytest fixtures for MOC Study DB API tests."""
from __future__ import annotations

import pytest
from django.test import Client


@pytest.fixture
def api_client() -> Client:
    return Client()
