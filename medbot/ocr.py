"""Apple Vision и правила извлечения пар из одностраничной таблицы."""

import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

CELL = re.compile(r"[HL↑↓*+!\s]*([<>≤≥]?\s*-?\d+(?:[.,]\d+)?)[HL↑↓*+!%\s]*", re.I)


def extract_pairs(boxes, *, strip_colon=True):
    """Базовая эвристика, без эталона и словаря показателей."""
    if not boxes:
        return []
    height = statistics.median(b["h"] for b in boxes)
    numbers = []
    for b in boxes:
        text = b["text"].strip()
        if strip_colon:
            text = text.removeprefix(":").lstrip()
        match = CELL.fullmatch(text)
        if match and 0.18 < b["x"] < 0.78:
            numbers.append((b, match[1].strip()))
    if not numbers:
        return []
    # Столбец результатов содержит много чисел с близкой координатой x.
    center = max(
        (b["x"] for b, _ in numbers), key=lambda x: sum(abs(c["x"] - x) < 0.055 for c, _ in numbers)
    )
    answers = []
    for cell, value in numbers:
        if abs(cell["x"] - center) > 0.070:
            continue
        left = [
            b
            for b in boxes
            if b["x"] + b["w"] < cell["x"] + 0.01
            and abs(b["y"] - cell["y"]) <= height * 0.82
            and sum(c.isalpha() for c in b["text"]) >= 2
        ]
        if not left:
            continue
        name = min(left, key=lambda b: abs(b["y"] - cell["y"]))["text"]
        answers.append({"name": name.strip().rstrip(":").strip(), "value": value})
    return answers


class VisionError(RuntimeError):
    """Системный OCR недоступен либо вернул некорректный результат."""


def vision_available():
    return sys.platform == "darwin" and shutil.which("swift") is not None


def recognize(image: bytes) -> dict:
    """Передаём байты через stdin. Текст документа не попадает в логи."""
    if not vision_available():
        raise VisionError("Для OCR нужны macOS и Swift.")
    command = [
        "swift",
        "-module-cache-path",
        str(Path(tempfile.gettempdir()) / "medbot-module-cache"),
        str(Path(__file__).with_name("vision.swift")),
    ]
    try:
        result = subprocess.run(command, input=image, capture_output=True, check=True, timeout=90)
        page = json.loads(result.stdout)
        if not isinstance(page, dict) or not isinstance(page.get("boxes"), list):
            raise VisionError("Неверный ответ Apple Vision.")
        return page
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Превышено время ожидания OCR.") from exc
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        raise VisionError("Не удалось запустить Apple Vision.") from exc


def extract(image: bytes) -> list[dict[str, str]]:
    return extract_pairs(recognize(image)["boxes"])
