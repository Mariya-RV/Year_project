"""Локальное сравнение моделей на зафиксированном наборе. Запуск python -m scripts.benchmark ENGINE."""

import argparse
import csv
import json
import os
import subprocess
from pathlib import Path

from medbot.evaluation import load_documents, table_counts
from medbot.ocr import extract_pairs, recognize

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "baseline"


def paddle_engine():
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(ROOT / ".venv/paddle/cache"))
    os.environ.setdefault("PADDLE_PDX_MODEL_SOURCE", "bos")
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    from paddleocr import PaddleOCR

    return PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="cyrillic_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        enable_mkldnn=False,
        cpu_threads=4,
    )


def paddle_pairs(engine, path):
    from PIL import Image

    with Image.open(path) as image:
        width, height = image.size
    result = next(iter(engine.predict(str(path))))
    boxes = []
    for text, (x, y, x2, y2) in zip(result["rec_texts"], result["rec_boxes"], strict=True):
        boxes.append(
            dict(
                text=text,
                x=x / width,
                y=(y + y2) / (2 * height),
                w=(x2 - x) / width,
                h=(y2 - y) / height,
            )
        )
    return extract_pairs(boxes)


def docker_pairs(path, original):
    # Вызов функции сервиса внутри локального контейнера без записи в базу.
    expression = '_pass(data, "eng+rus", "6")' if original else "extract(data)"
    cmd = (
        "import sys,json; from medbot.tesseract import _pass,extract; "
        "data=sys.stdin.buffer.read(); print(json.dumps(" + expression + "))"
    )
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-c", cmd],
        cwd=ROOT,
        input=path.read_bytes(),
        capture_output=True,
        check=True,
        timeout=130,
    )
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "engine", choices=["cloud", "vision", "tesseract", "tesseract_base", "paddle"]
    )
    model = parser.parse_args().engine
    with (BASE / "selected_images.csv").open(encoding="utf-8-sig") as file:
        sample = list(csv.DictReader(file))
    ids = [row["image_id"] for row in sample]
    gold = load_documents(BASE / "ground_truth", ids)
    if model == "cloud":
        cloud = load_documents(BASE / "predictions/cloud_vlm", ids)
    if model == "paddle":
        engine = paddle_engine()
    rows = []
    for page in sample:
        image_id = page["image_id"]
        path = ROOT / page["baseline_path"]
        if model == "cloud":
            pred = cloud[image_id]["results"]
        elif model == "vision":
            pred = extract_pairs(recognize(path.read_bytes())["boxes"])
        elif model.startswith("tesseract"):
            pred = docker_pairs(path, model == "tesseract_base")
        else:
            pred = paddle_pairs(engine, path)
        counts = table_counts(gold[image_id]["results"], pred)
        rows.append(dict(image_id=image_id, difficulty=page["difficulty"], model=model, **counts))
        print(image_id, counts["tp"], flush=True)
    target = BASE / "metrics" / f"cells_{model}.csv"
    target.parent.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
