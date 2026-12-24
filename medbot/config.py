from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    database_url: str = Field(default="sqlite:///./medbot.sqlite3", repr=False)


class Settings(DatabaseSettings):
    medbot_username: str = Field(default="student", min_length=1, max_length=80)
    medbot_password: SecretStr = Field(min_length=8)
    jwt_secret: SecretStr = Field(min_length=32)
    token_ttl_minutes: int = Field(default=30, ge=1, le=1440)
    ocr_engine: Literal["apple_vision", "tesseract"] = "apple_vision"
