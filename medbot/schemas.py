"""Контракт API. Бинарные данные передаются в JSON как стандартный Base64."""

import base64
import binascii
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

MAX_BYTES = 10 * 1024 * 1024


class Info(BaseModel):
    name: str
    version: str
    description: str
    model: str
    max_bytes: int


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    engine: str
    swift_on_macos: bool


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=256)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Срок действия в секундах")


class ForwardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_base64: str = Field(
        min_length=4,
        max_length=4 * ((MAX_BYTES + 2) // 3),
        description="Одна страница JPEG или PNG в Base64 без префикса data:, до 10 МиБ.",
        json_schema_extra={"contentEncoding": "base64"},
    )

    @field_validator("image_base64")
    @classmethod
    def validate_encoding(cls, value: str) -> str:
        try:
            decoded = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Ожидается изображение в формате Base64.") from None
        if not 0 < len(decoded) <= MAX_BYTES:
            raise ValueError("Недопустимый размер файла.")
        return value


class Pair(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    value: str


class Extraction(BaseModel):
    results: list[Pair]


class PredictionOut(Extraction):
    model_config = ConfigDict(from_attributes=True)
    id: int
    model: str
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        # SQLite теряет указание часового пояса при чтении сохранённых в UTC дат.
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
