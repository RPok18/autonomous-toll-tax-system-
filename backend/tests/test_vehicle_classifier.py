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
