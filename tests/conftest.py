"""Каждый тест получает свою временную базу и случайные учётные данные."""

import secrets
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from medbot.api import create_app
from medbot.config import Settings


@pytest.fixture
def settings(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.sqlite3'}",
        medbot_username="test-user",
        medbot_password=secrets.token_hex(16),
        jwt_secret=secrets.token_hex(32),
        token_ttl_minutes=5,
        ocr_engine="apple_vision",
    )
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, "head")
    return settings


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def login(settings):
    return {
        "username": settings.medbot_username,
        "password": settings.medbot_password.get_secret_value(),
    }


@pytest.fixture
def auth(client, login):
    response = client.post("/token", json=login)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
