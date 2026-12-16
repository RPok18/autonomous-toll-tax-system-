from __future__ import annotations

import pytest

from app.anpr.ocr_engine import TesseractOCREngine


@pytest.mark.parametrize(
    "plate",
    [
        "MH12AB1234",
        "MH121234",
        "MH12ABC1",
        "MH12ABC1234",
    ],
)
def test_recognize_accepts_indian_plate_formats(monkeypatch, plate: str):
    engine = TesseractOCREngine()
    monkeypatch.setattr(engine, "_try_multi_line", lambda crop: None)
    monkeypatch.setattr(engine, "_ocr_once", lambda crop: plate)
    monkeypatch.setattr(engine, "_perspective_candidates", lambda crop: [])

    assert engine.recognize(object()) == (plate, 0.85)


@pytest.mark.parametrize(
    "plate",
    [
        "MH1AB1234",
        "MH1234AB1234",
        "MH12ABCD1234",
        "MH12AB12345",
    ],
)
def test_recognize_does_not_mark_invalid_plate_formats_confident(monkeypatch, plate: str):
    engine = TesseractOCREngine()
    monkeypatch.setattr(engine, "_try_multi_line", lambda crop: None)
    monkeypatch.setattr(engine, "_ocr_once", lambda crop: plate)
    monkeypatch.setattr(engine, "_perspective_candidates", lambda crop: [])

    assert engine.recognize(object()) == (plate, 0.35)
