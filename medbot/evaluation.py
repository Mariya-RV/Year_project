"""Сравнение строк внутри страницы с учётом повторяющихся записей."""

import json
import re
from collections import Counter

from .ocr import extract_pairs, recognize

PAIR = ("name", "value")
FULL = PAIR + ("unit", "reference")


def load_documents(folder, ids):
    docs = {}
    for path in sorted(folder.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if (
            doc["image_id"] != path.stem
            or "date" not in doc
            or not isinstance(doc["results"], list)
        ):
            raise ValueError(f"{path.stem}: неверный формат документа")
        for row in doc["results"]:
            if set(row) != set(FULL) or any(
                t is not None and not isinstance(t, str) for t in row.values()
            ):
                raise ValueError(f"{path.stem}: неверный формат строки")
        docs[path.stem] = doc
    if set(docs) != set(ids):
        raise ValueError(f"Неполный набор документов в {folder.name}")
    return docs


def clean(field, text):
    if text is None:
        return None
    text = " ".join(text.split())
    if field == "unit":
        text = text.replace("µ", "μ")
    if field == "reference":
        text = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", text)
    return text


def score(gold, pred, fields, normalize=False):
    """Строгое взаимно однозначное совпадение внутри страницы с учётом повторов."""

    def rows(doc):
        return Counter(tuple(clean(k, r[k]) if normalize else r[k] for k in fields) for r in doc)

    tp = sum((rows(gold) & rows(pred)).values())
    return Counter(tp=tp, fp=len(pred) - tp, fn=len(gold) - tp)


def metrics(c):
    tp, fp, fn = c["tp"], c["fp"], c["fn"]
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        gold=tp + fn,
        predicted=tp + fp,
        precision=round(100 * tp / (tp + fp), 2) if tp + fp else None,
        recall=round(100 * tp / (tp + fn), 2) if tp + fn else None,
        f1=round(200 * tp / (2 * tp + fp + fn), 2) if 2 * tp + fp + fn else None,
    )


def evaluate_vision(paths, gold):
    """Один запуск OCR на страницу, два разбора тех же блоков. Возвращаем только счётчики."""
    scores, timings = [], []
    for path in paths:
        page = recognize(path.read_bytes())
        image_id = path.stem
        timings.append(
            dict(
                image_id=image_id,
                revision=page["revision"],
                seconds=round(page["seconds"], 4),
                boxes=len(page["boxes"]),
            )
        )
        for model, strip in (("vision_rules", False), ("vision_colon", True)):
            pairs = extract_pairs(page["boxes"], strip_colon=strip)
            counts = score(gold[image_id]["results"], pairs, PAIR)
            scores.append(dict(image_id=image_id, model=model, **counts))
    return scores, timings


def edit_distance(reference: str, predicted: str) -> int:
    """Расстояние Левенштейна, одна строка матрицы в памяти."""
    previous = list(range(len(predicted) + 1))
    for i, a in enumerate(reference, start=1):
        current = [i]
        for j, b in enumerate(predicted, start=1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def table_counts(gold, pred):
    """Сводка для сравнения OCR без сохранения самих медицинских результатов."""

    def serialize(rows):
        return "\n".join("\t".join(r[k] or "" for k in PAIR) for r in rows)

    text = serialize(gold)
    return dict(
        **score(gold, pred, PAIR),
        names=score(gold, pred, ("name",))["tp"],
        values=score(gold, pred, ("value",))["tp"],
        chars=len(text),
        edits=edit_distance(text, serialize(pred)),
    )
