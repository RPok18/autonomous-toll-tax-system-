from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import VehicleClass


@dataclass
class ANPRSignal:
    """One plate-read outcome for a single lane pass."""

    plate_number: str | None
    confidence: float  # 0.0-1.0
    vehicle_class: VehicleClass | None = None
    vehicle_class_confidence: float | None = None
    requires_review: bool = False
    review_reason: str | None = None


def normalize_plate_number(value: str | None) -> str | None:
    """Normalize OCR text using the plate format used by the toll system."""
    if value is None:
        return None
    normalized = "".join(character for character in value.upper() if character.isalnum())
    return normalized or None


class BaseANPRReader:
    """Interface both the real pipeline and the simulator implement, so
    fusion and the API layer never need to know which one is behind it."""

    def read(self, frame) -> ANPRSignal:
        raise NotImplementedError

    def health_check(self) -> dict:
        raise NotImplementedError