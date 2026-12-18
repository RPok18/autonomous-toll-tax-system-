from types import SimpleNamespace

from app.anpr.pipeline import ANPRPipeline
from app.anpr.reader import ANPRSignal
from app.models.enums import VehicleClass


class StubVehicleClassifier:
    def classify(self, frame):
        return VehicleClass.THREE_AXLE, 0.93


def test_pipeline_adds_vehicle_type_to_anpr_signal():
    pipeline = ANPRPipeline(vehicle_classifier=StubVehicleClassifier())
    pipeline.preprocess = lambda frame: {"original": frame}
    pipeline.detect_plate_region = lambda pre: object()
    pipeline.run_ocr = lambda crop: ANPRSignal("MH12AB1234", 0.98)
    frame = SimpleNamespace()

    signal = pipeline.read(frame)

    assert signal.plate_number == "MH12AB1234"
    assert signal.vehicle_class is VehicleClass.THREE_AXLE
    assert signal.vehicle_class_confidence == 0.93


def test_pipeline_marks_missing_plate_for_review():
    pipeline = ANPRPipeline()
    pipeline.preprocess = lambda frame: {"original": frame}
    pipeline.detect_plate_region = lambda pre: None

    signal = pipeline.run_ocr(None)

    assert signal.plate_number is None
    assert signal.confidence == 0.0
    assert signal.requires_review is True
    assert signal.review_reason == "plate_not_detected"


def test_pipeline_marks_low_confidence_plate_for_review():
    class StubOCR:
        def recognize(self, crop):
            return "MH12AB1234", 0.35

    pipeline = ANPRPipeline(ocr_engine=StubOCR())
    signal = pipeline.run_ocr(object())

    assert signal.plate_number == "MH12AB1234"
    assert signal.requires_review is True
    assert signal.review_reason == "low_confidence_plate"


def test_pipeline_invalid_frame_returns_review_signal():
    pipeline = ANPRPipeline()

    signal = pipeline.read(None)

    assert signal.plate_number is None
    assert signal.requires_review is True
    assert signal.review_reason == "invalid_frame"
