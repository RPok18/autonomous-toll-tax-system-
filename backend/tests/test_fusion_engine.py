from app.anpr.reader import ANPRSignal
from app.config import get_settings
from app.fusion.fusion_engine import FusionEngine
from app.models.enums import IdentificationMethod
from app.rfid.simulator import RFIDReadResult


def test_fusion_resolves_agreeing_anpr_and_rfid():
    result = FusionEngine().resolve(
        ANPRSignal("MH12AB1234", 0.9),
        RFIDReadResult("TAG-1", 0.9, 20, True),
        "mh12 ab1234",
    )

    assert result.identification_method is IdentificationMethod.HYBRID_AGREED
    assert result.is_exception is False


def test_fusion_uses_configured_primary_signal_on_conflict(monkeypatch):
    monkeypatch.setattr(get_settings(), "fusion_primary_signal", "rfid")

    result = FusionEngine().resolve(
        ANPRSignal("MH12AB1234", 0.9),
        RFIDReadResult("TAG-1", 0.9, 20, True),
        "DL8CAB1234",
    )

    assert result.identification_method is IdentificationMethod.HYBRID_RFID_PRIMARY
    assert result.plate_number == "DL8CAB1234"
    assert result.is_exception is True


def test_fusion_marks_low_confidence_anpr_as_exception():
    result = FusionEngine().resolve(
        ANPRSignal("MH12AB1234", 0.30),
        RFIDReadResult(None, 0.0, 20, False),
    )

    assert result.identification_method is IdentificationMethod.UNRESOLVED
    assert result.is_exception is True
    assert "low_confidence_anpr" in result.notes


def test_fusion_rfid_fallback_marks_low_confidence_anpr_for_review():
    result = FusionEngine().resolve(
        ANPRSignal("MH12AB1234", 0.30),
        RFIDReadResult("TAG-1", 0.9, 20, True),
        "MH12AB1234",
    )

    assert result.identification_method is IdentificationMethod.RFID_ONLY
    assert result.is_exception is True
    assert "low_confidence_anpr" in result.notes
