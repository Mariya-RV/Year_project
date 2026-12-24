"""Проверка входного документа, выбор OCR и операции с историей."""

from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from . import database, ocr, tesseract
from .schemas import MAX_BYTES

MAX_PIXELS = 20_000_000


def validate_image(content: bytes) -> bytes:
    if not content:
        raise HTTPException(400, "Пустой файл.")
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Файл больше 10 МиБ.")
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"JPEG", "PNG"} or getattr(image, "is_animated", False):
                raise HTTPException(415, "Нужен один статический JPEG или PNG.")
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(413, "Разрешение больше 20 Мп.")
            image.load()
            if image.getexif().get(274, 1) != 1:
                output = BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(output, "PNG")
                return output.getvalue()
    except Image.DecompressionBombError:
        raise HTTPException(413, "Слишком большое разрешение.") from None
    except UnidentifiedImageError:
        raise HTTPException(415, "Не удалось распознать JPEG или PNG.") from None
    except (OSError, SyntaxError, ValueError):
        raise HTTPException(400, "Повреждённое изображение.") from None
    return content


def recognize(content: bytes, engine: str) -> list[dict[str, str]]:
    image = validate_image(content)
    try:
        if engine == "tesseract":
            return tesseract.extract(image)
        return ocr.extract(image)
    except (ocr.VisionError, tesseract.TesseractError) as exc:
        raise HTTPException(503, str(exc)) from None
    except TimeoutError:
        raise HTTPException(504, "Превышено время ожидания OCR.") from None


def predict(db: Session, owner: str, engine: str, image: bytes) -> database.Prediction:
    # Не открываем транзакцию на время работы OCR.
    pairs = recognize(image, engine)
    return database.save_prediction(db, owner, engine, pairs)


def owned_prediction(db: Session, owner: str, prediction_id: int) -> database.Prediction:
    record = db.get(database.Prediction, prediction_id)
    if record is None:
        raise HTTPException(404, "Запись не найдена.")
    if record.owner != owner:
        raise HTTPException(403, "Эта запись принадлежит другому пользователю.")
    return record
