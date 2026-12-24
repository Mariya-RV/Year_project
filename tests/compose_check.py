"""Явный запуск через pytest tests/compose_check.py. Только отдельный проект Docker."""

import base64
import os
import secrets
import subprocess
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def stack():
    # Каждый запуск получает свои контейнеры, порт, хранилище и пароли.
    name = "medbot-check-" + secrets.token_hex(6)
    env = dict(
        os.environ,
        API_PORT="0",
        MEDBOT_USERNAME="compose-test",
        TOKEN_TTL_MINUTES="30",
        JWT_SECRET=secrets.token_hex(32),
        MEDBOT_PASSWORD=secrets.token_hex(24),
        POSTGRES_PASSWORD=secrets.token_hex(24),
    )

    def compose(*args):
        return subprocess.check_output(
            ["docker", "compose", "-f", "compose.yaml", "-p", name, *args],
            cwd=ROOT,
            env=env,
            text=True,
            timeout=600,
        ).strip()

    try:
        compose("up", "--build", "-d", "--wait")
        yield compose, {"username": env["MEDBOT_USERNAME"], "password": env["MEDBOT_PASSWORD"]}
    finally:
        compose("down", "--volumes", "--rmi", "local")


def test_compose_real_ocr_and_persistence(stack):
    compose, credentials = stack

    def connect():
        return httpx.Client(
            base_url="http://" + compose("port", "api", "8000"), timeout=90, trust_env=False
        )

    assert compose("exec", "-T", "api", "id", "-u") == "10001"
    compose("exec", "-T", "api", "alembic", "check")
    with connect() as client:
        assert client.get("/info").json()["model"] == "tesseract"
        token = client.post("/token", json=credentials).raise_for_status().json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        data = {"image_base64": base64.b64encode((ROOT / "demo.png").read_bytes()).decode()}
        record = client.post("/forward", headers=auth, json=data).raise_for_status().json()
        assert record["results"] == [
            {"name": "Alpha", "value": "12.3"},
            {"name": "Beta", "value": "45"},
            {"name": "Gamma", "value": "7.8"},
        ]
        path = f"/history/{record['id']}"
        assert client.delete(path).status_code == 401
        assert client.get(path, headers=auth).json() == record

    compose("up", "-d", "--force-recreate", "--wait")
    with connect() as client:
        assert client.get("/history", headers=auth).json() == [record]
        assert client.delete(path, headers=auth).status_code == 204

    compose("up", "-d", "--force-recreate", "--wait")
    with connect() as client:
        assert client.get(path, headers=auth).status_code == 404
        assert client.get("/history", headers=auth).json() == []
