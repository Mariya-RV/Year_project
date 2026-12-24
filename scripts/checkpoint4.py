"""Демонстрация ЧП4. Запуск из корня проекта через python -m scripts.checkpoint4."""

import base64
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from medbot.api import create_app
from medbot.config import Settings
from medbot.database import Prediction, Reading

ROOT = Path(__file__).resolve().parents[1]


def run(database: Path):
    # Отдельная база для демонстрации, без доступа к истории пользователя.
    if database.exists():
        raise FileExistsError(database)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{database.resolve()}",
        jwt_secret=secrets.token_hex(32),
        medbot_username="demo",
        medbot_password=secrets.token_hex(20),
        ocr_engine="apple_vision",
    )
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, "head")
    with TestClient(create_app(settings)) as client:
        credentials = dict(
            username=settings.medbot_username, password=settings.medbot_password.get_secret_value()
        )
        token = client.post("/token", json=credentials).raise_for_status().json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        data = {"image_base64": base64.b64encode((ROOT / "demo.png").read_bytes()).decode()}
        record = client.post("/forward", headers=headers, json=data).raise_for_status().json()
        expected = [("Alpha", "12.3"), ("Beta", "45"), ("Gamma", "7.8")]
        assert [(r["name"], r["value"]) for r in record["results"]] == expected
        print("POST /forward ·", record["model"], record["results"])

    with TestClient(create_app(settings)) as client:
        response = client.get("/history", headers=headers)
        assert response.raise_for_status().json() == [record]
        with Session(client.app.state.engine) as db:
            rows = db.execute(
                select(Prediction.id, Reading.name, Reading.value)
                .join(Reading)
                .order_by(Reading.id)
            ).all()
            assert rows == [(record["id"], name, value) for name, value in expected]
            print("SQLite · predictions.id = readings.prediction_id", rows)
        print("GET /history после перезапуска · 1 запуск, 3 значения")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        run(Path(folder) / "demo.sqlite3")
