import unittest
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from medbot import ocr
from medbot.evaluation import FULL, PAIR, score


def image_bytes(fmt="PNG"):
    data = BytesIO()
    Image.new("RGB", (240, 160), "white").save(data, fmt)
    return data.getvalue()


BOXES = [
    dict(text="Alpha", x=0.10, y=0.30, w=0.1, h=0.02),
    dict(text=": 12.3", x=0.51, y=0.30, w=0.1, h=0.02),
    dict(text="Beta", x=0.10, y=0.50, w=0.1, h=0.02),
    dict(text="<0,50", x=0.51, y=0.50, w=0.1, h=0.02),
]
RESULTS = [dict(name="Alpha", value="12.3"), dict(name="Beta", value="<0,50")]


class ExtractionTests(unittest.TestCase):
    def test_parser(self):
        self.assertEqual(ocr.extract_pairs(BOXES, strip_colon=False), RESULTS[1:])
        self.assertEqual(ocr.extract_pairs(BOXES), RESULTS)
        self.assertEqual(ocr.extract_pairs([]), [])

    def test_one_to_one(self):
        self.assertEqual(score(RESULTS, RESULTS[::-1], PAIR)["tp"], 2)
        self.assertEqual(score(RESULTS, RESULTS[:1] * 2, PAIR), {"tp": 1, "fp": 1, "fn": 1})

    def test_format_does_not_change_strict_result(self):
        row = dict(name="Alpha", value="12.30", unit="µL", reference="10 - 15")
        other = dict(row, unit="μL", reference="10-15")
        self.assertEqual(score([row], [other], FULL)["tp"], 0)
        self.assertEqual(score([row], [other], FULL, True)["tp"], 1)
        self.assertEqual(score([row], [dict(other, value="12.3")], FULL, True)["tp"], 0)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG"])
def test_preview_does_not_save(client, auth, fmt):
    with patch.object(ocr, "recognize", return_value={"boxes": BOXES}):
        response = client.post("/extract", files={"file": ("sample.png", image_bytes(fmt))})
    assert response.status_code == 200
    assert response.json() == {"results": RESULTS}
    assert client.get("/history", headers=auth).json() == []


def test_empty_page(client):
    with patch.object(ocr, "recognize", return_value={"boxes": []}):
        response = client.post("/extract", files={"file": ("blank.png", image_bytes())})
    assert response.json() == {"results": []}


def test_upload_errors(client):
    def upload(data):
        return client.post("/extract", files={"file": ("sample.png", data)})

    with patch.object(ocr, "recognize") as recognize:
        assert client.post("/extract").status_code == 422
        assert upload(b"").status_code == 400
        assert upload(b"fake png").status_code == 415
        assert upload(image_bytes("GIF")).status_code == 415
        with patch("medbot.service.MAX_BYTES", 12):
            assert upload(image_bytes()).status_code == 413
        with patch("medbot.service.MAX_PIXELS", 100):
            assert upload(image_bytes()).status_code == 413
        recognize.assert_not_called()


@pytest.mark.parametrize(
    "exc,status", [(ocr.VisionError("OCR недоступен"), 503), (TimeoutError(), 504)]
)
def test_ocr_errors(client, exc, status):
    with patch.object(ocr, "recognize", side_effect=exc):
        assert (
            client.post("/extract", files={"file": ("x.png", image_bytes())}).status_code == status
        )
