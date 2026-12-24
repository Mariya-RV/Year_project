import base64
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Response, UploadFile
from sqlalchemy import select

from . import auth, database, ocr, service
from .dependencies import Config, Database, User
from .schemas import (
    MAX_BYTES,
    Extraction,
    ForwardInput,
    Health,
    Info,
    Login,
    PredictionOut,
    Token,
)

router = APIRouter()
PredictionId = Annotated[int, Path(ge=1)]
UNAUTHORIZED = {401: {"description": "Отсутствует, неверен или просрочен JWT"}}
ACCESS = {
    **UNAUTHORIZED,
    403: {"description": "Чужая запись"},
    404: {"description": "Запись не найдена"},
}


@router.get("/info", tags=["Сервис"])
def info(request: Request, config: Config) -> Info:
    """Описание модели и формата входных данных."""
    return Info(
        name=request.app.title,
        version=request.app.version,
        description=request.app.description,
        model=config.ocr_engine,
        max_bytes=MAX_BYTES,
    )


@router.get("/health", tags=["Сервис"])
def health(config: Config, db: Database) -> Health:
    """Проверка связи с базой без запуска распознавания."""
    db.execute(select(1))
    return Health(engine=config.ocr_engine, swift_on_macos=ocr.vision_available())


@router.post(
    "/token", tags=["Авторизация"], responses={401: {"description": "Неверные учётные данные"}}
)
def token(data: Login, config: Config) -> Token:
    """Получить JWT и вставить access_token в Authorize."""
    return auth.issue_token(data, config)


@router.post(
    "/forward", response_model=PredictionOut, tags=["Распознавание"], responses=UNAUTHORIZED
)
def forward(data: ForwardInput, user: User, config: Config, db: Database):
    """Распознать изображение в Base64 и сохранить результат в личной истории."""
    return service.predict(db, user, config.ocr_engine, base64.b64decode(data.image_base64))


@router.post("/extract", response_model=Extraction, tags=["Распознавание"])
def extract(file: UploadFile, config: Config):
    """Предпросмотр одного JPEG или PNG без записи в базу."""
    return {"results": service.recognize(file.file.read(MAX_BYTES + 1), config.ocr_engine)}


@router.get(
    "/history", response_model=list[PredictionOut], tags=["История"], responses=UNAUTHORIZED
)
def history(
    user: User,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    model: Annotated[str | None, Query(min_length=1, max_length=40)] = None,
    indicator: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
):
    """Личные записи по возрастанию id. Фильтры по движку и точному названию показателя."""
    return database.list_predictions(db, user, model, indicator, limit, offset)


@router.get(
    "/history/{prediction_id}", response_model=PredictionOut, tags=["История"], responses=ACCESS
)
def detail(prediction_id: PredictionId, user: User, db: Database):
    """Прочитать одно сохранённое распознавание."""
    return service.owned_prediction(db, user, prediction_id)


@router.delete("/history/{prediction_id}", status_code=204, tags=["История"], responses=ACCESS)
def delete(prediction_id: PredictionId, user: User, db: Database) -> Response:
    """Удалить своё распознавание вместе с его показателями."""
    database.delete_prediction(db, service.owned_prediction(db, user, prediction_id))
    return Response(status_code=204)
