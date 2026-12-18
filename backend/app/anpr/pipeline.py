from __future__ import annotations

import cv2

from app.anpr.cv_detector import TextBandPlateDetector
from app.anpr.ocr_engine import TesseractOCREngine
from app.anpr.reader import ANPRSignal, BaseANPRReader, normalize_plate_number
from app.anpr.vehicle_classifier import VehicleClassifier


class ANPRPipeline(BaseANPRReader):
    """Real detection+OCR pipeline. Each stage is a seam: swap in an actual
    model (e.g. a YOLO-based plate detector + a trained OCR model for
    Indian plate fonts) without touching callers, which only ever see
    ANPRSignal via read(). Defaults to a horizontal-projection text-band
    detector and Tesseract OCR, which is adequate for a controlled toll
    plaza camera feed but not a research-grade detector.
    """

    def __init__(
        self,
        detector=None,
        ocr_engine=None,
        vehicle_classifier: VehicleClassifier | None = None,
        min_confidence: float = 0.55,
    ):
        self.detector = detector or TextBandPlateDetector()
        self.ocr_engine = ocr_engine or TesseractOCREngine()
        self.vehicle_classifier = vehicle_classifier
        if not 0.0 <= min_confidence <= 1.0:
            raise ValueError("min_confidence must be between 0 and 1")
        self.min_confidence = min_confidence

    def preprocess(self, frame):
        """Grayscale, denoise, edge-detect. Returns both the original
        frame (needed later for cropping/OCR) and the edge map (needed
        for the text-band detector)."""
        if (
            frame is None
            or getattr(frame, "ndim", 0) != 3
            or min(frame.shape[:2]) == 0
        ):
            raise ValueError("frame must be a non-empty BGR image")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.bilateralFilter(gray, 11, 17, 17)
        edged = cv2.Canny(gray, 30, 200)
        return {"original": frame, "edged": edged}

    def detect_plate_region(self, frame):
        """frame here is the dict returned by preprocess(). Returns the
        cropped plate region from the original frame, or None if no
        text-like band was found."""
        return self.detector.detect(frame)

    def run_ocr(self, plate_crop) -> ANPRSignal:
        """Run OCR on the cropped plate and return a confidence score."""
        text, confidence = self.ocr_engine.recognize(plate_crop)
        normalized = normalize_plate_number(text)
        if normalized is None:
            return ANPRSignal(
                plate_number=None,
                confidence=0.0,
                requires_review=True,
                review_reason="plate_not_detected",
            )
        if confidence < self.min_confidence:
            return ANPRSignal(
                plate_number=normalized,
                confidence=confidence,
                requires_review=True,
                review_reason="low_confidence_plate",
            )
        return ANPRSignal(plate_number=normalized, confidence=confidence)

    def read(self, frame) -> ANPRSignal:
        try:
            pre = self.preprocess(frame)
        except (AttributeError, cv2.error, ValueError):
            return ANPRSignal(
                plate_number=None,
                confidence=0.0,
                requires_review=True,
                review_reason="invalid_frame",
            )
        crop = self.detect_plate_region(pre)
        signal = self.run_ocr(crop)
        if self.vehicle_classifier is not None:
            signal.vehicle_class, signal.vehicle_class_confidence = self.vehicle_classifier.classify(frame)
        return signal

    def health_check(self) -> dict:
        ocr_ok = self.ocr_engine.health_check()
        return {
            "status": "online" if ocr_ok else "degraded",
            "mode": "live",
        }