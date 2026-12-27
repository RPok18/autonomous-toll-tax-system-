from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import ExemptionType, IdentificationMethod, PaymentStatus
from app.toll.calculator import (
    BaseChargeCalculator,
    ExemptionReviewRequiredError,
    LocalResidentDiscountRule,
    MissingTollDataError,
    NightSurchargeRule,
    ReturnTripDiscountRule,
    TariffNotFoundError,
    TollCalculator,
)


class StubTariffRepository:
    def __init__(self, tariff):
        self.tariff = tariff

    def resolve(self, trip, vehicle, charge_date):
        return self.tariff

    def get_entry_plaza(self, trip):
        return None

    def find_prior_open_toll_transaction(self, trip, vehicle, charge_time, window_hours):
        return None


class StubBaseChargeCalculator:
    def calculate(self, trip, tariff):
        return Decimal("25.00")


class SurchargeRule:
    def apply(self, trip, vehicle, tariff, base_amount, charge_time):
        return {
            "rule": "test_surcharge",
            "effect": "surcharge",
            "amount": Decimal("5.00"),
        }


def make_context():
    trip = SimpleNamespace(
        trip_id=uuid4(),
        segment_id=None,
        entry_plaza_id=uuid4(),
        exit_plaza_id=None,
        entry_time=None,
        exit_time=None,
        distance_travelled_km=None,
    )
    vehicle = SimpleNamespace(
        vehicle_id=uuid4(),
        plate_number="MH12AB1234",
        vehicle_class="car",
        registration_state="MH",
    )
    tariff = SimpleNamespace(
        tariff_id=uuid4(),
        base_fare=Decimal("20.00"),
        rate_per_km=None,
        currency="INR",
    )
    trip.entry_time = datetime.now(timezone.utc)
    return trip, vehicle, tariff


def test_calculator_accepts_replaced_base_pricing_service():
    trip, vehicle, tariff = make_context()
    calculator = TollCalculator(
        object(),
        tariff_repository=StubTariffRepository(tariff),
        base_charge_calculator=StubBaseChargeCalculator(),
        charge_rules=[],
    )

    transaction = calculator.calculate(
        trip,
        vehicle,
        identification_method=IdentificationMethod.MANUAL,
    )

    assert transaction.base_amount == Decimal("25.00")
    assert transaction.amount_charged == Decimal("25.00")


def test_calculator_supports_open_closed_principle_via_custom_rules():
    trip, vehicle, tariff = make_context()
    calculator = TollCalculator(
        object(),
        tariff_repository=StubTariffRepository(tariff),
        base_charge_calculator=BaseChargeCalculator(),
        charge_rules=[SurchargeRule()],
    )

    transaction = calculator.calculate(trip, vehicle)

    assert transaction.surcharge_amount == Decimal("5.00")
    assert transaction.amount_charged == Decimal("25.00")


def test_base_charge_calculator_uses_base_fare_plus_distance_rate():
    trip = SimpleNamespace(segment_id=uuid4(), distance_travelled_km=Decimal("12.5"))
    tariff = SimpleNamespace(base_fare=Decimal("30.00"), rate_per_km=Decimal("2.40"))

    amount = BaseChargeCalculator().calculate(trip, tariff)

    assert amount == Decimal("60.00")


def test_closed_toll_requires_travel_distance():
    trip = SimpleNamespace(segment_id=uuid4(), distance_travelled_km=None)
    tariff = SimpleNamespace(base_fare=Decimal("30.00"), rate_per_km=Decimal("2.40"))

    try:
        BaseChargeCalculator().calculate(trip, tariff)
        assert False, "expected MissingTollDataError"
    except MissingTollDataError:
        pass


def test_return_trip_discount_applies_inside_window():
    trip = SimpleNamespace(entry_plaza_id=uuid4())
    vehicle = SimpleNamespace(vehicle_id=uuid4())
    tariff = SimpleNamespace(
        return_trip_discount_percent=Decimal("50.00"),
        return_trip_window_hours=24,
    )
    repository = StubTariffRepository(tariff)
    repository.find_prior_open_toll_transaction = lambda *args: SimpleNamespace(
        transaction_id=uuid4()
    )

    result = ReturnTripDiscountRule(repository).apply(
        trip,
        vehicle,
        tariff,
        Decimal("100.00"),
        datetime.now(timezone.utc),
    )

    assert result["effect"] == "discount"
    assert result["rule"] == "return_trip_discount"
    assert result["amount"] == Decimal("50.00")


def test_local_resident_discount_uses_matching_plaza_and_vehicle_states():
    trip = SimpleNamespace(entry_plaza_id=uuid4())
    vehicle = SimpleNamespace(registration_state="MH")
    tariff = SimpleNamespace(local_resident_discount_percent=Decimal("20.00"))
    repository = StubTariffRepository(tariff)
    repository.get_entry_plaza = lambda *args: SimpleNamespace(state_code="MH")

    result = LocalResidentDiscountRule(repository).apply(
        trip,
        vehicle,
        tariff,
        Decimal("50.00"),
        datetime.now(timezone.utc),
    )

    assert result["effect"] == "discount"
    assert result["amount"] == Decimal("10.00")


def test_night_surcharge_applies_during_window_and_not_during_day():
    tariff = SimpleNamespace(night_surcharge_percent=Decimal("25.00"))

    night = NightSurchargeRule().apply(
        None,
        None,
        tariff,
        Decimal("80.00"),
        datetime.now(timezone.utc).replace(hour=23, minute=0),
    )
    day = NightSurchargeRule().apply(
        None,
        None,
        tariff,
        Decimal("80.00"),
        datetime.now(timezone.utc).replace(hour=12, minute=0),
    )

    assert night["amount"] == Decimal("20.00")
    assert day is None


def test_discount_is_capped_at_base_amount_and_audited():
    trip, vehicle, tariff = make_context()
    tariff.local_resident_discount_percent = Decimal("150.00")

    class DiscountRule:
        def apply(self, trip, vehicle, tariff, base_amount, charge_time):
            return {
                "rule": "test_discount",
                "effect": "discount",
                "amount": Decimal("100.00"),
            }

    calculator = TollCalculator(
        object(),
        tariff_repository=StubTariffRepository(tariff),
        base_charge_calculator=BaseChargeCalculator(),
        charge_rules=[DiscountRule()],
    )

    transaction = calculator.calculate(trip, vehicle)

    assert transaction.discount_amount == Decimal("20.00")
    assert transaction.amount_charged == Decimal("0.00")
    audit = next(rule for rule in transaction.applied_rules if rule["rule"] == "test_discount")
    assert audit["capped"] is True
    assert audit["amount"] == "20.00"


def test_expired_tariff_is_rejected():
    trip, vehicle, tariff = make_context()
    tariff.effective_from = date(2024, 1, 1)
    tariff.effective_to = date(2024, 12, 31)
    trip.entry_time = datetime(2025, 1, 1, tzinfo=timezone.utc)

    calculator = TollCalculator(
        object(),
        tariff_repository=StubTariffRepository(tariff),
        base_charge_calculator=StubBaseChargeCalculator(),
        charge_rules=[],
    )

    try:
        calculator.calculate(trip, vehicle)
        assert False, "expected TariffNotFoundError"
    except TariffNotFoundError:
        pass


def test_presidential_vehicle_is_exempt_without_tariff_lookup():
    trip, vehicle, tariff = make_context()
    vehicle.is_exempt = True
    vehicle.exemption_category = ExemptionType.PRESIDENT.value
    vehicle.exemption_evidence_reference = "credential-record-123"
    vehicle.exemption_verified_at = datetime.now(timezone.utc)
    vehicle.exemption_verified_by = "operator-1"
    vehicle.exemption_valid_from = date.today()

    class MustNotResolve:
        def resolve(self, *args, **kwargs):
            assert False, "exempt vehicles must not require a tariff"

    calculator = TollCalculator(
        object(),
        tariff_repository=MustNotResolve(),
        base_charge_calculator=BaseChargeCalculator(),
        charge_rules=[],
    )

    try:
        calculator.calculate(trip, vehicle)
        assert False, "expected per-pass context review"
    except ExemptionReviewRequiredError as exc:
        assert "context confirmation" in str(exc)

    transaction = calculator.calculate(trip, vehicle, exemption_context_confirmed=True)

    assert transaction.amount_charged == Decimal("0.00")
    assert transaction.tariff_id is None
    assert transaction.payment_status == PaymentStatus.WAIVED
    assert transaction.applied_rules == [
        {
            "rule": "exempt_vehicle",
            "effect": "exemption",
            "exemption_category": ExemptionType.PRESIDENT.value,
            "exemption_scope_state": None,
            "context_confirmed": True,
            "amount": "0.00",
        }
    ]


def test_unverified_exemption_is_held_for_review_before_tariff_lookup():
    trip, vehicle, tariff = make_context()
    vehicle.is_exempt = True
    vehicle.exemption_category = ExemptionType.PRESIDENT.value

    class MustNotResolve:
        def resolve(self, *args, **kwargs):
            assert False, "unverified exemption must be reviewed before tariff lookup"

    calculator = TollCalculator(
        object(),
        tariff_repository=MustNotResolve(),
        base_charge_calculator=BaseChargeCalculator(),
        charge_rules=[],
    )

    try:
        calculator.calculate(trip, vehicle)
        assert False, "expected ExemptionReviewRequiredError"
    except ExemptionReviewRequiredError as exc:
        assert "evidence" in str(exc)
