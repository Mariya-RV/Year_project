"""JWT одного пользователя, заданного при запуске."""

from datetime import datetime, timedelta, timezone
from secrets import compare_digest

import jwt
from fastapi import HTTPException

from .config import Settings
from .schemas import Login, Token


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Требуется действительная авторизация.", headers={"WWW-Authenticate": "Bearer"}
    )


def issue_token(data: Login, config: Settings) -> Token:
    user_ok = compare_digest(data.username.encode(), config.medbot_username.encode())
    password_ok = compare_digest(
        data.password.get_secret_value().encode(),
        config.medbot_password.get_secret_value().encode(),
    )
    if not (user_ok and password_ok):
        raise unauthorized()
    now = datetime.now(timezone.utc)
    lifetime = timedelta(minutes=config.token_ttl_minutes)
    token = jwt.encode(
        {"sub": config.medbot_username, "iat": now, "exp": now + lifetime},
        config.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return Token(access_token=token, expires_in=int(lifetime.total_seconds()))


def verify_token(token: str, config: Settings) -> str:
    try:
        claims = jwt.decode(
            token,
            config.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
    except (jwt.InvalidTokenError, TypeError, ValueError):
        raise unauthorized() from None
    if claims["sub"] != config.medbot_username:
        raise unauthorized()
    return claims["sub"]
