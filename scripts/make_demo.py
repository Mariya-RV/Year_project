"""Создать синтетический тестовый бланк для локальной демонстрации API."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

if __name__ == "__main__":
    page = Image.new("RGB", (1400, 900), "white")
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 46)
    rows = [
        ("Test", "Result", "Unit"),
        ("Alpha", ": 12.3", "mg/L"),
        ("Beta", "45", "g/L"),
        ("Gamma", "7.8", "mg/L"),
    ]
    for i, row in enumerate(rows):
        for x, text in zip([110, 660, 1070], row):
            draw.text((x, 150 + 150 * i), text, fill="black", font=font)
    page.save(Path(__file__).resolve().parents[1] / "demo.png")
