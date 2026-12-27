from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import ExemptionType, LegacyExemptionType, PaymentStatus, VehicleClass
from app.models.exemption_beneficiary import ExemptionBeneficiary
from app.models.plaza import Plaza
from app.models.vehicle import Vehicle
from app.policy.rules_engine import PolicyEngine, TollContext
from app.schemas.vehicle import VehicleCreate
from app.toll.calculator import ExemptionReviewRequiredError, TollCalculator


class FakeQuery:
    def __init__(self, model, *, plaza=None, beneficiary=None, registrations=None):
        self.model = model
        self.plaza = plaza
        self.beneficiary = beneficiary
        self.registrations = registrations or []

    def filter(self, *args):
        return self

    def filter_by(self, **kwargs):
        return self

    def first(self):
        if self.model is Plaza:
            return self.plaza
        if self.model is ExemptionBeneficiary:
            return self.beneficiary
        return None

    def all(self):
        return self.registrations


class FakeSession:
    def __init__(self, *, plaza=None, beneficiary=None, registrations=None):
        self.plaza = plaza
        self.beneficiary = beneficiary
        self.registrations = registrations or []

    def query(self, model):
        return FakeQuery(
            model,
            plaza=self.plaza,
            beneficiary=self.beneficiary,
            registrations=self.registrations,
        )


class MustNotResolve:
    def resolve(self, *args, **kwargs):
        raise AssertionError("an eligible exemption must not resolve a tariff")


class NormalTariff:
    def resolve(self, *args, **kwargs):
        return SimpleNamespace(
            tariff_id=uuid4(),
            base_fare=Decimal("25.00"),
            rate_per_km=None,
            currency="INR",
            return_trip_discount_percent=0,
            local_resident_discount_percent=0,
            night_surcharge_percent=0,
        )

    def find_prior_open_toll_transaction(self, *args, **kwargs):
        return None


def make_trip_and_vehicle(category=ExemptionType.AMBULANCE, scope_state=None):
    beneficiary_id = uuid4()
    trip = SimpleNamespace(
        trip_id=uuid4(),
        segment_id=None,
        entry_plaza_id=uuid4(),
        exit_plaza_id=None,
        entry_time=datetime.now(timezone.utc),
        exit_time=None,
        distance_travelled_km=None,
    )
    vehicle = SimpleNamespace(
        vehicle_id=uuid4(),
        plate_number="MH12AB1234",
        vehicle_class="car_jeep_van",
        is_exempt=True,
        exemption_category=category.value,
        exemption_evidence_reference="verified-record",
        exemption_verified_at=datetime.now(timezone.utc),
        exemption_verified_by="operator-1",
        exemption_valid_from=date.today(),
        exemption_valid_until=None,
        exemption_scope_state=scope_state,
        exemption_beneficiary_id=beneficiary_id,
        fastag_id="TAG-1",
    )
    return trip, vehicle, beneficiary_id


def test_vehicle_exemption_requires_category_and_evidence():
    with pytest.raises(ValidationError):
        VehicleCreate(is_exempt=True)

    with pytest.raises(ValidationError):
        VehicleCreate(
            is_exempt=True,
            exemption_category=ExemptionType.AMBULANCE,
        )


def test_vehicle_class_alone_does_not_create_simulated_exemption():
    policy = PolicyEngine()

    for vehicle_class in (VehicleClass.TWO_WHEELER, VehicleClass.EXEMPT_OTHER):
        result = policy.compute("unknown", vehicle_class, TollContext())
        assert result.amount_charged > 0

    explicitly_exempt = policy.compute(
        "unknown",
        VehicleClass.EXEMPT_OTHER,
        TollContext(is_exempt=True, exemption_category=ExemptionType.AMBULANCE.value),
    )
    assert explicitly_exempt.amount_charged == 0

    legacy_category = policy.compute(
        "unknown",
        VehicleClass.EXEMPT_OTHER,
        TollContext(
            is_exempt=True,
            exemption_category=LegacyExemptionType.GOVERNMENT.value,
        ),
    )
    assert legacy_category.amount_charged > 0


def test_scoped_exemption_only_waives_inside_its_state():
    trip, vehicle, _ = make_trip_and_vehicle(scope_state="MH")
    matching_db = FakeSession(plaza=SimpleNamespace(state_code="MH"))
    matching = TollCalculator(
        matching_db,
        tariff_repository=MustNotResolve(),
        charge_rules=[],
    ).calculate(trip, vehicle)
    assert matching.payment_status == PaymentStatus.WAIVED

    out_of_scope_db = FakeSession(plaza=SimpleNamespace(state_code="DL"))
    out_of_scope = TollCalculator(
        out_of_scope_db,
        tariff_repository=NormalTariff(),
        charge_rules=[],
    ).calculate(trip, vehicle)
    assert out_of_scope.amount_charged == Decimal("25.00")
    assert out_of_scope.payment_status == PaymentStatus.PENDING


def test_mp_exemption_needs_both_verified_state_scoped_fastags():
    trip, vehicle, beneficiary_id = make_trip_and_vehicle(ExemptionType.MP, "DL")
    beneficiary = SimpleNamespace(
        exemption_beneficiary_id=beneficiary_id,
        exemption_category=ExemptionType.MP.value,
        state_code="MH",
    )
    registrations = [
        SimpleNamespace(
            exemption_scope_state="DL",
            exemption_valid_until=None,
        ),
        SimpleNamespace(
            exemption_scope_state="MH",
            exemption_valid_until=None,
        ),
    ]
    db = FakeSession(
        plaza=SimpleNamespace(state_code="DL"),
        beneficiary=beneficiary,
        registrations=registrations,
    )
    waived = TollCalculator(
        db,
        tariff_repository=MustNotResolve(),
        charge_rules=[],
    ).calculate(trip, vehicle, exemption_context_confirmed=True)
    assert waived.payment_status == PaymentStatus.WAIVED

    db.registrations = registrations[:1]
    with pytest.raises(ExemptionReviewRequiredError, match="exactly two"):
        TollCalculator(
            db,
            tariff_repository=MustNotResolve(),
            charge_rules=[],
        ).calculate(trip, vehicle, exemption_context_confirmed=True)
