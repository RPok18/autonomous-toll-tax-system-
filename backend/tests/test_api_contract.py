from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.transactions import _list_transaction_history
from app.schemas.exception import ExceptionCreate
from app.schemas.transaction import TransactionCreate
from app.schemas.vehicle import TollChargeRequest, normalize_plate_number
from app.models.enums import ExceptionType, IdentificationMethod, PaymentStatus


class EmptyQuery:
    def filter_by(self, **filters):
        return self

    def filter(self, criterion):
        return self

    def order_by(self, *ordering):
        return self

    def offset(self, offset):
        return self

    def limit(self, limit):
        return self

    def all(self):
        return []


class EmptySession:
    def query(self, model):
        return EmptyQuery()


def test_plate_normalization_contract():
    assert normalize_plate_number(" mh 12-ab 1234 ") == "MH12AB1234"
    assert normalize_plate_number(" --- ") is None


def test_toll_charge_request_normalizes_plate_and_plaza():
    request = TollChargeRequest(
        plate_number="mh 12-ab 1234",
        plaza_code=" plz-a ",
        lane_id="lane-1",
    )

    assert request.plate_number == "MH12AB1234"
    assert request.plaza_code == "PLZ-A"


def test_toll_charge_request_rejects_empty_normalized_plate():
    with pytest.raises(ValidationError, match="plate_number must contain letters or digits"):
        TollChargeRequest(
            plate_number=" --- ",
            plaza_code="PLZ-A",
        )


def test_transaction_create_contract_defaults():
    transaction = TransactionCreate(plaza_id="00000000-0000-0000-0000-000000000001", lane_id="AUTO")

    assert transaction.identification_method == IdentificationMethod.UNRESOLVED
    assert transaction.discount_amount == Decimal("0")
    assert transaction.surcharge_amount == Decimal("0")
    assert transaction.amount_charged == Decimal("0")
    assert transaction.currency == "INR"
    assert transaction.payment_status == PaymentStatus.PENDING
    assert transaction.applied_rules == []
    assert transaction.is_exception is False


def test_exception_create_contract_values():
    exception = ExceptionCreate(
        exception_type=ExceptionType.LOW_CONFIDENCE_PLATE,
        lane_id="LANE-1",
        details="Plate confidence below configured threshold",
    )

    assert exception.exception_type == ExceptionType.LOW_CONFIDENCE_PLATE
    assert exception.resolved is False


def test_transaction_history_rejects_timezone_naive_range():
    with pytest.raises(HTTPException) as exc_info:
        _list_transaction_history(
            EmptySession(),
            start_time=datetime(2026, 12, 14),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "start_time must include a timezone"


def test_transaction_history_rejects_reversed_range():
    now = datetime.now(timezone.utc)

    with pytest.raises(HTTPException) as exc_info:
        _list_transaction_history(
            EmptySession(),
            start_time=now,
            end_time=now - timedelta(seconds=1),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "start_time must be before or equal to end_time"


def test_transaction_history_normalizes_and_accepts_valid_range():
    now = datetime.now(timezone.utc)

    result = _list_transaction_history(
        EmptySession(),
        plate_number="mh 12-ab 1234",
        start_time=now - timedelta(hours=1),
        end_time=now,
        limit=100,
        offset=0,
    )

    assert result == []
