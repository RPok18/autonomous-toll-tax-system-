from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import IdentificationMethod
from app.toll.calculator import BaseChargeCalculator, TollCalculator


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
