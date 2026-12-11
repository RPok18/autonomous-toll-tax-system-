from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

from sqlalchemy.dialects.postgresql import insert

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.models.plaza_reference import PlazaReference

SOURCE_NAME = "india-toll-plazas"
LATEST_JSON = "india-toll-plazas-main/data/latest.json"
DEFAULT_ARCHIVE = Path(__file__).resolve().parents[2] / "india-toll-plazas-main.zip"


def _decimal(value: object, field: str, issues: list[str]) -> Decimal | None:
    if value in (None, ""):
        issues.append(f"missing_{field}")
        return None
    try:
        parsed = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        issues.append(f"invalid_{field}")
        return None
    if not parsed.is_finite():
        issues.append(f"invalid_{field}")
        return None
    return parsed


def _source_datetime(value: object, issues: list[str]) -> datetime | None:
    if value in (None, ""):
        issues.append("missing_last_updated")
        return None
    if not isinstance(value, str):
        issues.append("invalid_last_updated")
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        issues.append("invalid_last_updated")
        return None
    if parsed.tzinfo is None:
        issues.append("naive_last_updated")
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def normalize_record(record: object) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise ValueError("Each plaza record must be a JSON object")

    external_id = str(record.get("tollplaza_id", "")).strip()
    if not external_id:
        raise ValueError("Plaza record is missing tollplaza_id")

    issues: list[str] = []
    name_value = record.get("tollplaza_name")
    name = str(name_value).strip() if name_value not in (None, "") else None
    if name is None:
        issues.append("missing_name")
    elif len(name) > 150:
        issues.append("name_exceeds_operational_limit")

    state_value = record.get("state_name")
    state_name = " ".join(str(state_value).split()).upper() if state_value not in (None, "") else None
    if state_name is None:
        issues.append("missing_state_name")

    latitude = _decimal(record.get("latitude"), "latitude", issues)
    longitude = _decimal(record.get("longitude"), "longitude", issues)
    if latitude is not None and not Decimal("-90") <= latitude <= Decimal("90"):
        issues.append("latitude_out_of_range")
        latitude = None
    if longitude is not None and not Decimal("-180") <= longitude <= Decimal("180"):
        issues.append("longitude_out_of_range")
        longitude = None
    if (latitude is None) != (longitude is None):
        issues.append("incomplete_coordinates")

    active_value = record.get("active")
    active = active_value if isinstance(active_value, bool) else None
    if active is None:
        issues.append("missing_or_invalid_active_status")

    updated_at = _source_datetime(record.get("last_updated"), issues)
    highway_number_value = record.get("nh_no")
    highway_number = (
        str(highway_number_value).strip()[:50]
        if highway_number_value not in (None, "")
        else None
    )
    if highway_number is None:
        issues.append("missing_highway_number")

    data_source = str(record.get("data_source")).strip().lower() if record.get("data_source") else None
    if data_source not in {"nhai", "state"}:
        issues.append("unknown_data_source")
    data_confidence = (
        str(record.get("data_confidence")).strip().lower()
        if record.get("data_confidence")
        else None
    )
    if data_confidence not in {"complete", "partial", "verified"}:
        issues.append("unknown_data_confidence")

    return {
        "plaza_reference_id": f"{SOURCE_NAME}:{external_id}",
        "source_name": SOURCE_NAME,
        "external_id": external_id,
        "name": name,
        "state_name": state_name,
        "highway_number": highway_number,
        "latitude": latitude,
        "longitude": longitude,
        "active": active,
        "data_source": data_source,
        "data_confidence": data_confidence,
        "source_updated_at": updated_at,
        "quality_issues": issues,
        "source_record": record,
        "imported_at": datetime.now(timezone.utc),
    }


def load_records(archive_path: Path) -> list[dict]:
    try:
        with ZipFile(archive_path) as archive:
            raw = archive.read(LATEST_JSON)
    except (BadZipFile, KeyError) as exc:
        raise ValueError(f"Could not read {LATEST_JSON} from {archive_path}") from exc

    try:
        records = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{LATEST_JSON} is not valid UTF-8 JSON") from exc
    if not isinstance(records, list):
        raise ValueError(f"{LATEST_JSON} must contain a JSON array")

    normalized = [normalize_record(record) for record in records]
    id_counts = Counter(row["external_id"] for row in normalized)
    duplicates = sorted(item for item, count in id_counts.items() if count > 1)
    if duplicates:
        raise ValueError(f"Duplicate tollplaza_id values: {', '.join(duplicates[:10])}")

    for field in ("tollplaza_code", "tollplaza_name"):
        seen: dict[str, list[int]] = {}
        for index, record in enumerate(records):
            value = record.get(field)
            if value not in (None, ""):
                key = " ".join(str(value).split()).casefold()
                seen.setdefault(key, []).append(index)
        for indexes in seen.values():
            if len(indexes) > 1:
                for index in indexes:
                    normalized[index]["quality_issues"].append(f"duplicate_{field}")

    return normalized


def report(rows: list[dict]) -> None:
    issue_counts: dict[str, int] = {}
    for row in rows:
        for issue in row["quality_issues"]:
            issue_counts[issue] = issue_counts.get(issue, 0) + 1

    print(f"Plaza records: {len(rows)}")
    print(f"Records with review flags: {sum(bool(row['quality_issues']) for row in rows)}")
    print("Review flags:")
    if not issue_counts:
        print("  none")
    for issue, count in sorted(issue_counts.items()):
        print(f"  {issue}: {count}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load India toll plaza records into the non-billing reference table."
    )
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Upsert the records into PostgreSQL. Without this flag, only validate and report.",
    )
    args = parser.parse_args()

    rows = load_records(args.archive)
    report(rows)
    if not args.apply:
        print("Dry run only; database was not changed. Pass --apply to import.")
        return

    db = SessionLocal()
    try:
        statement = insert(PlazaReference).values(rows)
        updates = {
            column.name: getattr(statement.excluded, column.name)
            for column in PlazaReference.__table__.columns
            if column.name not in {"plaza_reference_id", "source_name", "external_id"}
        }
        db.execute(
            statement.on_conflict_do_update(
                constraint="uq_plaza_references_source_external",
                set_=updates,
            )
        )
        db.commit()
        print(f"Imported {len(rows)} plaza reference records.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
