import base64
import secrets
import time
from io import BytesIO

import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from medbot import ocr
from medbot.api import create_app
from medbot.database import Reading
from medbot.tesseract import parse_tsv


@pytest.fixture
def payload():
    buf = BytesIO()
    Image.new("RGB", (240, 160), "white").save(buf, "PNG")
    return {"image_base64": base64.b64encode(buf.getvalue()).decode("ascii")}


@pytest.fixture
def boxes(monkeypatch):
    # Тестируем полный путь HTTP → проверка PNG → парсер → ORM без системного OCR.
    results = [
        {"text": "Alpha", "x": 0.10, "y": 0.3, "w": 0.18, "h": 0.05},
        {"text": ": 12.30", "x": 0.5, "y": 0.3, "w": 0.08, "h": 0.05},
    ]
    monkeypatch.setattr(ocr, "recognize", lambda image: {"boxes": results})
    return results


def test_service_description_and_schemas(client):
    response = client.get("/info")
    assert response.status_code == 200
    assert response.json()["name"] == "MedBot"
    assert "показател" in response.json()["description"]
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert {"Login", "Token", "ForwardInput", "PredictionOut", "Pair", "Info"} <= set(
        spec["components"]["schemas"]
    )
    assert spec["paths"]["/forward"]["post"]["security"] == [{"HTTPBearer": []}]


def test_token_and_login(client, settings, login):
    assert client.post("/token", json=dict(login, password="incorrect")).status_code == 401
    assert client.post("/token", json=dict(login, username="other")).status_code == 401
    token = client.post("/token", json=login).json()
    claims = jwt.decode(
        token["access_token"], settings.jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert claims["sub"] == login["username"]
    assert claims["exp"] - claims["iat"] == token["expires_in"] == 300


def test_forward_and_read(client, auth, payload, boxes):
    response = client.post("/forward", headers=auth, json=payload)
    assert response.status_code == 200
    record = response.json()
    assert record["results"] == [{"name": "Alpha", "value": "12.30"}]
    assert record["model"] == "apple_vision"
    assert "image_base64" not in record and "owner" not in record
    assert client.get("/history", headers=auth).json() == [record]
    assert client.get(f"/history/{record['id']}", headers=auth).json() == record


@pytest.mark.parametrize("data", [{}, {"image_base64": "not-base64!"}, {"image_base64": ""}])
def test_bad_request(client, auth, data):
    response = client.post("/forward", headers=auth, json=data)
    assert response.status_code == 422
    assert "not-base64!" not in response.text
    assert client.get("/history", headers=auth).json() == []


def test_rejected_token_cannot_change_history(client, settings, auth, payload, boxes):
    record = client.post("/forward", headers=auth, json=payload).json()
    secret = settings.jwt_secret.get_secret_value()
    subject = {"sub": settings.medbot_username}
    headers = [
        {},
        {"Authorization": "Bearer invalid"},
        {"Authorization": "Basic wrong"},
        {
            "Authorization": "Bearer "
            + jwt.encode(dict(subject, exp=int(time.time()) - 1), secret, algorithm="HS256")
        },
        {"Authorization": "Bearer " + jwt.encode(subject, secret, algorithm="HS256")},
        {
            "Authorization": "Bearer "
            + jwt.encode(
                dict(subject, exp=int(time.time()) + 60), secrets.token_hex(32), algorithm="HS256"
            )
        },
    ]
    for header in headers:
        assert client.get("/history", headers=header).status_code == 401
        assert client.post("/forward", headers=header, json=payload).status_code == 401
        denied = client.delete(f"/history/{record['id']}", headers=header)
        assert denied.status_code == 401
        assert denied.headers["www-authenticate"] == "Bearer"
    assert client.get("/history", headers=auth).json() == [record]


def test_forbidden_and_restart(settings, login, boxes, payload):
    # Независимые приложения и соединения с одним файлом SQLite.
    with TestClient(create_app(settings)) as original:
        token = original.post("/token", json=login).json()["access_token"]
        auth = {"Authorization": "Bearer " + token}
        record = original.post("/forward", headers=auth, json=payload).json()
        url = f"/history/{record['id']}"
        assert original.delete(url).status_code == 401

    other_settings = settings.model_copy(update={"medbot_username": "other-user"})
    with TestClient(create_app(other_settings)) as other:
        token = other.post("/token", json=dict(login, username="other-user")).json()["access_token"]
        other_auth = {"Authorization": "Bearer " + token}
        assert other.get("/history", headers=other_auth).json() == []
        assert other.get(url, headers=other_auth).status_code == 403
        assert other.delete(url, headers=other_auth).status_code == 403

    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(url, headers=auth).json() == record
        assert restarted.delete(url, headers=auth).status_code == 204

    with TestClient(create_app(settings)) as final:
        assert final.get(url, headers=auth).status_code == 404
        assert final.delete(url, headers=auth).status_code == 404
        assert final.get("/history", headers=auth).json() == []
        with Session(final.app.state.engine) as db:
            assert db.scalars(select(Reading)).all() == []


def test_filter_before_pagination(client, auth, payload, boxes):
    expected = []
    for name in ["Beta", "Alpha", "Alpha", "Beta", "Alpha", "Alpha", "Beta"]:
        boxes[0]["text"] = name
        row = client.post("/forward", headers=auth, json=payload).json()
        if name == "Alpha":
            expected.append(row)

    def history(**params):
        return client.get("/history", params=params, headers=auth)

    first = history(indicator="Alpha", model="apple_vision", limit=2, offset=0).json()
    second = history(indicator="Alpha", model="apple_vision", limit=2, offset=2).json()
    assert first + second == expected
    assert len({r["id"] for r in first + second}) == 4
    assert history(indicator="Missing").json() == history(model="missing").json() == []
    assert history(offset=100).json() == []
    for params in ({"limit": 0}, {"limit": -1}, {"offset": -1}, {"limit": 101}):
        assert history(**params).status_code == 422


def test_tesseract_table():
    tsv = """level page block par line word left top width height conf text
1 1 0 0 0 0 0 0 1000 800 -1 -
5 1 1 1 1 1 80 300 60 25 99 Red
5 1 1 1 1 2 150 300 70 25 99 Cells
5 1 1 1 1 3 510 300 15 25 99 :
5 1 1 1 1 4 540 300 45 25 99 4.12"""
    assert ocr.extract_pairs(parse_tsv(tsv.replace(" ", "\t"))) == [
        {"name": "Red Cells", "value": "4.12"}
    ]
