"""Pytest configuration and shared test fixtures."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.config import settings


@pytest.fixture(scope="session")
def client():
    auto_refresh_hours = settings.auto_refresh_hours
    settings.auto_refresh_hours = 0
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        settings.auto_refresh_hours = auto_refresh_hours
