from __future__ import annotations

from typing import Protocol

from ultralytics import YOLO

from app.models.enums import VehicleClass


class VehicleClassifier(Protocol):
    def classify(self, frame) -> tuple[VehicleClass | None, float | None]:
        ...


class YoloVehicleClassifier:
    """Detects and classifies vehicles using a fine-tuned YOLO model."""

    def __init__(self, weights_path: str, conf_threshold: float = 0.25):
        if not 0.0 <= conf_threshold <= 1.0:
            raise ValueError("conf_threshold must be between 0 and 1")
        self.model = YOLO(weights_path)
        self.conf_threshold = conf_threshold
        names = self.model.names
        self.class_names = names if isinstance(names, dict) else dict(enumerate(names))
        known_classes = {vehicle_class.value for vehicle_class in VehicleClass}
        invalid_names = [name for name in self.class_names.values() if name not in known_classes]
        if invalid_names:
            raise ValueError(f"Model contains unsupported vehicle classes: {invalid_names}")

    def classify(self, frame) -> tuple[VehicleClass | None, float | None]:
        results = self.model.predict(frame, conf=self.conf_threshold, verbose=False)
        if not results or len(results[0].boxes) == 0:
            return None, None

        boxes = results[0].boxes
        best_idx = int(boxes.conf.argmax())
        class_id = int(boxes.cls[best_idx])
        confidence = float(boxes.conf[best_idx])
        if confidence < self.conf_threshold:
            return None, None
        if class_id not in self.class_names:
            return None, None
        class_name = self.class_names[class_id]
        return VehicleClass(class_name), confidence
