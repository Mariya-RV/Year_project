from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .auth import unauthorized, verify_token
from .config import Settings


def settings(request: Request) -> Settings:
    return request.app.state.settings


Config = Annotated[Settings, Depends(settings)]
bearer = HTTPBearer(auto_error=False)


def current_user(
    config: Config,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise unauthorized()
    return verify_token(credentials.credentials, config)


def session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


User = Annotated[str, Depends(current_user)]
Database = Annotated[Session, Depends(session)]
