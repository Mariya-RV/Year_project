"""Точка входа для Uvicorn. Схема базы создаётся отдельно через Alembic."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine

from .config import Settings
from .routes import router


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings()
        app.state.settings = config
        engine = create_engine(config.database_url, pool_pre_ping=True, hide_parameters=True)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="MedBot",
        version="1.0.0",
        lifespan=lifespan,
        description="Извлечение числовых показателей из JPEG и PNG с личной историей анализов.",
    )
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Не дублируем в ответе пароль или содержимое изображения.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()
                ]
            },
        )

    return app


app = create_app()
