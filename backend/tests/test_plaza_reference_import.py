from datetime import datetime, timezone
from decimal import Decimal

import pytest

from scripts.import_plaza_reference import normalize_record


def test_normalize_record_preserves_source_data_and_flags_invalid_coordinates():
    record = {
        "tollplaza_id": 45,
        "tollplaza_name": "  Sample Plaza  ",
        "state_name": "Tamil Nadu",
        "latitude": "91.2",
        "longitude": "78.5",
        "active": True,
        "data_source": "nhai",
        "data_confidence": "complete",
        "last_updated": "2026-07-07T08:52:02Z",
        "nh_no": " 44 ",
    }

    normalized = normalize_record(record)

    assert normalized["external_id"] == "45"
    assert normalized["name"] == "Sample Plaza"
    assert normalized["state_name"] == "TAMIL NADU"
    assert normalized["latitude"] is None
    assert normalized["longitude"] == Decimal("78.5")
    assert normalized["source_updated_at"] == datetime(2026, 7, 7, 8, 52, 2, tzinfo=timezone.utc)
    assert "latitude_out_of_range" in normalized["quality_issues"]
    assert "incomplete_coordinates" in normalized["quality_issues"]
    assert normalized["source_record"] is record


def test_normalize_record_rejects_missing_stable_source_id():
    with pytest.raises(ValueError, match="missing tollplaza_id"):
        normalize_record({"tollplaza_name": "No ID Plaza"})


def test_normalize_record_flags_non_finite_coordinates():
    record = {
        "tollplaza_id": "46",
        "latitude": "NaN",
        "longitude": "78.5",
    }

    normalized = normalize_record(record)

    assert normalized["latitude"] is None
    assert "invalid_latitude" in normalized["quality_issues"]
    assert "incomplete_coordinates" in normalized["quality_issues"]
