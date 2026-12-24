"""Предобученный OCR в Linux. Преобразуем TSV Tesseract в блоки для общего парсера."""

import subprocess

from .ocr import extract_pairs


class TesseractError(RuntimeError):
    pass


def parse_tsv(text: str) -> list[dict]:
    boxes = []
    width = height = 0
    right = last_height = 0
    previous_line = None
    for line in text.splitlines()[1:]:
        fields = line.split("\t", 11)
        if len(fields) != 12:
            continue
        if fields[0] == "1":
            width, height = map(int, fields[8:10])
        if fields[0] != "5" or not fields[11].strip():
            continue
        if width <= 0 or height <= 0:
            raise TesseractError("Отсутствуют размеры страницы.")
        x, y, w, h = map(int, fields[6:10])
        line_id = fields[1:5]
        word = fields[11].strip()
        # Собираем соседние слова одной ячейки. Большой горизонтальный разрыв отделяет столбцы.
        if line_id == previous_line and x - right <= max(h, last_height) * 0.85:
            boxes[-1]["text"] += " " + word
            boxes[-1]["w"] = (x + w) / width - boxes[-1]["x"]
        else:
            boxes.append(
                dict(text=word, x=x / width, y=(y + h / 2) / height, w=w / width, h=h / height)
            )
        right, last_height = x + w, h
        previous_line = line_id
    return boxes


def _pass(image: bytes, languages: str, mode: str) -> list[dict[str, str]]:
    try:
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", languages, "--psm", mode, "tsv"],
            input=image,
            capture_output=True,
            timeout=60,
            check=True,
        )
        return extract_pairs(parse_tsv(proc.stdout.decode("utf-8")))
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Превышено время ожидания OCR.") from exc
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        raise TesseractError("Не удалось выполнить распознавание Tesseract.") from exc


def extract(image: bytes) -> list[dict[str, str]]:
    """При почти пустом результате повторить разбор как одноколоночной страницы."""
    primary = _pass(image, "eng+rus", "6")
    if len(primary) >= 2:
        return primary
    alternative = _pass(image, "rus+eng", "4")
    return alternative if len(alternative) > len(primary) else primary
