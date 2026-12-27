from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Protocol

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.enums import (
    ExemptionType,
    IdentificationMethod,
    PaymentStatus,
    VehicleClass,
)
from app.models.exemption_beneficiary import ExemptionBeneficiary
from app.models.plaza import Plaza
from app.models.tariff import Tariff
from app.models.transaction import Transaction
from app.models.trip import Trip
from app.models.vehicle import Vehicle
from app.policy.exemptions import BENEFICIARY_LIMITED, PASS_CONTEXT_REQUIRED, exemption_type
from app.policy.rules_engine import PolicyEngine, TollContext

# Standard night-surcharge window used by most Indian toll plazas.
NIGHT_START = time(22, 0)
NIGHT_END = time(6, 0)


class TollCalculationError(ValueError):
    """Base exception for toll calculations that cannot be completed safely."""


class MissingTollDataError(TollCalculationError):
    """Raised when required trip, vehicle, tariff, or charge data is missing."""


class TariffNotFoundError(TollCalculationError):
    """Raised when no tariff row covers the trip's scope, vehicle class,
    and date. The caller decides whether to retry, flag an exception
    record, or fall back to a default — this service does not guess."""


class ExemptionReviewRequiredError(TollCalculationError):
    """Raised when an exemption claim needs human review before tolling."""


CENT = Decimal("0.01")


def _as_decimal(value, field_name: str) -> Decimal:
    if value is None:
        raise MissingTollDataError(f"{field_name} is required")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MissingTollDataError(f"{field_name} must be a valid decimal") from exc
    if not amount.is_finite():
        raise MissingTollDataError(f"{field_name} must be a finite decimal")
    return amount


def _money(value, field_name: str) -> Decimal:
    amount = _as_decimal(value, field_name)
    if amount < 0:
        raise MissingTollDataError(f"{field_name} cannot be negative")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class TariffRepository(Protocol):
    def resolve(self, trip: Trip, vehicle: Vehicle, charge_date: date) -> Tariff:
        ...

    def get_entry_plaza(self, trip: Trip) -> Plaza | None:
        ...

    def find_prior_open_toll_transaction(
        self,
        trip: Trip,
        vehicle: Vehicle,
        charge_time: datetime,
        window_hours: int,
    ) -> Transaction | None:
        ...


class ChargeRule(Protocol):
    def apply(
        self,
        trip: Trip,
        vehicle: Vehicle,
        tariff: Tariff,
        base_amount: Decimal,
        charge_time: datetime,
    ) -> dict | None:
        ...


class BaseChargeCalculator:
    def calculate(self, trip: Trip, tariff: Tariff) -> Decimal:
        if trip.segment_id is None:
            return _money(tariff.base_fare, "tariff.base_fare")

        distance = trip.distance_travelled_km
        if distance is None:
            raise MissingTollDataError("distance_travelled_km is required for closed tolling")
        distance = _as_decimal(distance, "distance_travelled_km")
        if distance < 0:
            raise MissingTollDataError("distance_travelled_km cannot be negative")

        base_fare = _money(tariff.base_fare, "tariff.base_fare")
        rate = _money(tariff.rate_per_km or Decimal("0"), "tariff.rate_per_km")
        return _money(base_fare + (rate * distance), "base_amount")


class SQLAlchemyTariffRepository:
    def __init__(self, db: Session):
        self.db = db

    def resolve(self, trip: Trip, vehicle: Vehicle, charge_date: date) -> Tariff:
        if trip.segment_id is not None:
            scope_filter = Tariff.segment_id == trip.segment_id
        else:
            scope_filter = Tariff.plaza_id == trip.entry_plaza_id

        tariff = (
            self.db.query(Tariff)
            .filter(
                scope_filter,
                Tariff.vehicle_class == vehicle.vehicle_class,
                Tariff.effective_from <= charge_date,
                or_(Tariff.effective_to.is_(None), Tariff.effective_to >= charge_date),
            )
            .order_by(Tariff.effective_from.desc())
            .first()
        )
        if tariff is None:
            scope_desc = (
                f"segment_id={trip.segment_id}"
                if trip.segment_id
                else f"plaza_id={trip.entry_plaza_id}"
            )
            raise TariffNotFoundError(
                f"No tariff found for {scope_desc}, vehicle_class={vehicle.vehicle_class}, "
                f"date={charge_date}"
            )
        return tariff

    def get_entry_plaza(self, trip: Trip) -> Plaza | None:
        return self.db.query(Plaza).filter(Plaza.plaza_id == trip.entry_plaza_id).first()

    def find_prior_open_toll_transaction(
        self,
        trip: Trip,
        vehicle: Vehicle,
        charge_time: datetime,
        window_hours: int,
    ) -> Transaction | None:
        if trip.segment_id is not None:
            return None

        window_start = charge_time - timedelta(hours=window_hours)
        return (
            self.db.query(Transaction)
            .filter(
                Transaction.vehicle_id == vehicle.vehicle_id,
                Transaction.plaza_id == trip.entry_plaza_id,
                Transaction.transaction_time >= window_start,
                Transaction.transaction_time < charge_time,
            )
            .first()
        )


class ReturnTripDiscountRule:
    def __init__(self, tariff_repository: TariffRepository):
        self.tariff_repository = tariff_repository

    def apply(
        self,
        trip: Trip,
        vehicle: Vehicle,
        tariff: Tariff,
        base_amount: Decimal,
        charge_time: datetime,
    ) -> dict | None:
        percent = _money(tariff.return_trip_discount_percent or Decimal("0"), "return_trip_discount_percent")
        if percent <= 0:
            return None
        if percent > Decimal("100"):
            raise MissingTollDataError("return_trip_discount_percent cannot exceed 100")

        prior_transaction = self.tariff_repository.find_prior_open_toll_transaction(
            trip,
            vehicle,
            charge_time,
            tariff.return_trip_window_hours,
        )
        if prior_transaction is None:
            return None

        amount = _money(base_amount * percent / Decimal("100"), "return_trip_discount_amount")
        return {
            "rule": "return_trip_discount",
            "effect": "discount",
            "percent": str(percent),
            "prior_transaction_id": str(prior_transaction.transaction_id),
            "amount": amount,
        }


class LocalResidentDiscountRule:
    def __init__(self, tariff_repository: TariffRepository):
        self.tariff_repository = tariff_repository

    def apply(
        self,
        trip: Trip,
        vehicle: Vehicle,
        tariff: Tariff,
        base_amount: Decimal,
        charge_time: datetime,
    ) -> dict | None:
        percent = _money(tariff.local_resident_discount_percent or Decimal("0"), "local_resident_discount_percent")
        if percent <= 0:
            return None
        if percent > Decimal("100"):
            raise MissingTollDataError("local_resident_discount_percent cannot exceed 100")

        plaza = self.tariff_repository.get_entry_plaza(trip)
        if plaza is None or vehicle.registration_state != plaza.state_code:
            return None

        amount = (base_amount * percent / Decimal("100")).quantize(Decimal("0.01"))
        return {
            "rule": "local_resident_discount",
            "effect": "discount",
            "percent": str(percent),
            "matched_state": plaza.state_code,
            "amount": amount,
        }


class NightSurchargeRule:
    def apply(
        self,
        trip: Trip,
        vehicle: Vehicle,
        tariff: Tariff,
        base_amount: Decimal,
        charge_time: datetime,
    ) -> dict | None:
        percent = _money(tariff.night_surcharge_percent or Decimal("0"), "night_surcharge_percent")
        if percent <= 0:
            return None

        local_time = charge_time.time()
        if not (local_time >= NIGHT_START or local_time < NIGHT_END):
            return None

        amount = (base_amount * percent / Decimal("100")).quantize(Decimal("0.01"))
        return {
            "rule": "night_surcharge",
            "effect": "surcharge",
            "percent": str(percent),
            "amount": amount,
        }


class TollCalculator:
    """Computes the fare for a completed (or completing) trip and builds
    the corresponding Transaction row. Does not commit — the caller owns
    the session/transaction boundary.
    """

    def __init__(
        self,
        db: Session,
        *,
        tariff_repository: TariffRepository | None = None,
        base_charge_calculator: BaseChargeCalculator | None = None,
        charge_rules: list[ChargeRule] | tuple[ChargeRule, ...] | None = None,
    ):
        self.db = db
        self.tariff_repository = tariff_repository or SQLAlchemyTariffRepository(db)
        self.base_charge_calculator = base_charge_calculator or BaseChargeCalculator()
        self.charge_rules = list(charge_rules) if charge_rules is not None else [
            ReturnTripDiscountRule(self.tariff_repository),
            LocalResidentDiscountRule(self.tariff_repository),
            NightSurchargeRule(),
        ]

    @staticmethod
    def calculate_simulated_amount(
        policy: PolicyEngine,
        plaza_id: str,
        vehicle_class: VehicleClass,
        context: TollContext,
    ) -> Decimal:
        """Return the configured policy amount for a simulated vehicle pass."""
        return Decimal(str(policy.compute(plaza_id, vehicle_class, context).amount_charged))

    def calculate(
        self,
        trip: Trip,
        vehicle: Vehicle,
        *,
        lane_id: str = "AUTO",
        identification_method: IdentificationMethod = IdentificationMethod.UNRESOLVED,
        plate_confidence: Decimal | None = None,
        tag_id: str | None = None,
        tag_confidence: Decimal | None = None,
        exemption_context_confirmed: bool = False,
    ) -> Transaction:
        if trip is None or vehicle is None:
            raise MissingTollDataError("trip and vehicle are required")
        charge_time = getattr(trip, "exit_time", None) or getattr(trip, "entry_time", None)
        if charge_time is None:
            raise MissingTollDataError("trip.entry_time or trip.exit_time is required")
        if not getattr(trip, "entry_plaza_id", None):
            raise MissingTollDataError("trip.entry_plaza_id is required")
        if getattr(vehicle, "vehicle_id", None) is None:
            raise MissingTollDataError("vehicle.vehicle_id is required")
        charge_date = charge_time.date()

        is_exempt = bool(getattr(vehicle, "is_exempt", False))
        category = exemption_type(getattr(vehicle, "exemption_category", None))
        if is_exempt:
            eligible_category = self._validate_exemption(
                trip,
                vehicle,
                category,
                charge_date,
                exemption_context_confirmed,
            )
            if eligible_category is not None:
                charging_plaza_id = trip.exit_plaza_id or trip.entry_plaza_id
                return Transaction(
                    plaza_id=charging_plaza_id,
                    lane_id=lane_id,
                    trip_id=trip.trip_id,
                    vehicle_id=vehicle.vehicle_id,
                    tariff_id=None,
                    plate_number=vehicle.plate_number,
                    plate_confidence=plate_confidence,
                    tag_id=tag_id,
                    tag_confidence=tag_confidence,
                    identification_method=identification_method,
                    vehicle_class=vehicle.vehicle_class,
                    base_amount=Decimal("0.00"),
                    discount_amount=Decimal("0.00"),
                    surcharge_amount=Decimal("0.00"),
                    amount_charged=Decimal("0.00"),
                    currency="INR",
                    payment_status=PaymentStatus.WAIVED,
                    applied_rules=[
                        {
                            "rule": "exempt_vehicle",
                            "effect": "exemption",
                            "exemption_category": eligible_category.value,
                            "exemption_scope_state": getattr(vehicle, "exemption_scope_state", None),
                            "context_confirmed": eligible_category in PASS_CONTEXT_REQUIRED,
                            "amount": "0.00",
                        }
                    ],
                    is_exception=False,
                )

        tariff = self._resolve_tariff(trip, vehicle, charge_date)
        self._validate_tariff(trip, vehicle, tariff, charge_date)
        base_amount = self._compute_base_amount(trip, tariff)

        applied_rules: list[dict] = [
            {
                "rule": "base_tariff",
                "tariff_id": str(tariff.tariff_id),
                "base_fare": str(tariff.base_fare),
                "rate_per_km": str(tariff.rate_per_km) if tariff.rate_per_km else None,
                "base_amount": str(base_amount),
            }
        ]

        discount_amount = Decimal("0")
        surcharge_amount = Decimal("0")
        for rule in self.charge_rules:
            result = rule.apply(trip, vehicle, tariff, base_amount, charge_time)
            if result is None:
                continue
            if not isinstance(result, dict) or "rule" not in result or "effect" not in result:
                raise MissingTollDataError("Charge rule result must include rule and effect")
            if "amount" not in result:
                raise MissingTollDataError(f"Charge rule {result['rule']} did not return an amount")

            requested_amount = _money(result["amount"], f"{result['rule']}_amount")
            audit_result = dict(result)
            if result.get("effect") == "surcharge":
                surcharge_amount += requested_amount
                audit_result["amount"] = str(requested_amount)
            elif result.get("effect") == "discount":
                remaining_discount = max(base_amount - discount_amount, Decimal("0"))
                applied_amount = min(requested_amount, remaining_discount)
                if applied_amount == Decimal("0"):
                    continue
                discount_amount += applied_amount
                audit_result["amount"] = str(applied_amount)
                if requested_amount > applied_amount:
                    audit_result["requested_amount"] = str(requested_amount)
                    audit_result["capped"] = True
            else:
                raise MissingTollDataError(
                    f"Charge rule {result['rule']} has unsupported effect: {result['effect']}"
                )
            applied_rules.append(audit_result)

        discount_amount = _money(min(discount_amount, base_amount), "discount_amount")
        surcharge_amount = _money(surcharge_amount, "surcharge_amount")
        amount_charged = _money(base_amount - discount_amount + surcharge_amount, "amount_charged")

        charging_plaza_id = trip.exit_plaza_id or trip.entry_plaza_id

        return Transaction(
            plaza_id=charging_plaza_id,
            lane_id=lane_id,
            trip_id=trip.trip_id,
            vehicle_id=vehicle.vehicle_id,
            tariff_id=tariff.tariff_id,
            plate_number=vehicle.plate_number,
            plate_confidence=plate_confidence,
            tag_id=tag_id,
            tag_confidence=tag_confidence,
            identification_method=identification_method,
            vehicle_class=vehicle.vehicle_class,
            base_amount=base_amount,
            discount_amount=discount_amount,
            surcharge_amount=surcharge_amount,
            amount_charged=amount_charged,
            currency=tariff.currency,
            payment_status=PaymentStatus.PENDING,
            applied_rules=applied_rules,
            is_exception=False,
        )

    def _validate_exemption(
        self,
        trip: Trip,
        vehicle: Vehicle,
        category: ExemptionType | None,
        charge_date: date,
        exemption_context_confirmed: bool,
    ) -> ExemptionType | None:
        if category is None:
            raise ExemptionReviewRequiredError("exemption category is missing or unsupported")
        if not getattr(vehicle, "exemption_evidence_reference", None):
            raise ExemptionReviewRequiredError("exemption evidence has not been recorded")
        if not getattr(vehicle, "exemption_verified_at", None) or not getattr(
            vehicle, "exemption_verified_by", None
        ):
            raise ExemptionReviewRequiredError("exemption enrollment has not been verified")

        valid_from = getattr(vehicle, "exemption_valid_from", None)
        valid_until = getattr(vehicle, "exemption_valid_until", None)
        if valid_from is None or valid_from > charge_date or (
            valid_until is not None and valid_until < charge_date
        ):
            raise ExemptionReviewRequiredError("exemption enrollment is outside its validity period")

        if category in BENEFICIARY_LIMITED:
            self._validate_beneficiary_registration(vehicle, category, charge_date)

        scope_state = getattr(vehicle, "exemption_scope_state", None)
        if scope_state:
            charging_plaza_id = trip.exit_plaza_id or trip.entry_plaza_id
            plaza = self.db.query(Plaza).filter(Plaza.plaza_id == charging_plaza_id).first()
            if plaza is None:
                raise ExemptionReviewRequiredError("plaza state is unavailable for scope validation")
            if str(plaza.state_code).upper() != str(scope_state).upper():
                return None

        if category in PASS_CONTEXT_REQUIRED and not exemption_context_confirmed:
            raise ExemptionReviewRequiredError(
                f"{category.value} requires per-pass official-use/context confirmation"
            )
        return category

    def _validate_beneficiary_registration(
        self,
        vehicle: Vehicle,
        category: ExemptionType,
        charge_date: date,
    ) -> None:
        beneficiary_id = getattr(vehicle, "exemption_beneficiary_id", None)
        scope_state = getattr(vehicle, "exemption_scope_state", None)
        fastag_id = getattr(vehicle, "fastag_id", None)
        if not all((beneficiary_id, scope_state, fastag_id)):
            raise ExemptionReviewRequiredError("beneficiary or FASTag enrollment is incomplete")

        beneficiary = (
            self.db.query(ExemptionBeneficiary)
            .filter_by(exemption_beneficiary_id=beneficiary_id)
            .first()
        )
        if beneficiary is None or beneficiary.exemption_category != category.value:
            raise ExemptionReviewRequiredError("exemption beneficiary record is missing or mismatched")

        registrations = (
            self.db.query(Vehicle)
            .filter(
                Vehicle.exemption_beneficiary_id == beneficiary_id,
                Vehicle.exemption_category == category.value,
                Vehicle.is_exempt.is_(True),
                Vehicle.exemption_verified_at.isnot(None),
                Vehicle.exemption_verified_by.isnot(None),
                Vehicle.exemption_evidence_reference.isnot(None),
                Vehicle.exemption_valid_from <= charge_date,
            )
            .all()
        )
        registrations = [
            item
            for item in registrations
            if item.exemption_valid_until is None or item.exemption_valid_until >= charge_date
        ]
        if category == ExemptionType.MP:
            expected_scopes = {"DL", str(beneficiary.state_code).upper()}
            scopes = {str(item.exemption_scope_state).upper() for item in registrations}
            if len(registrations) != 2 or scopes != expected_scopes:
                raise ExemptionReviewRequiredError(
                    "MP exemption requires exactly two verified FASTags for Delhi and the constituency state"
                )
        else:
            scopes = {str(item.exemption_scope_state).upper() for item in registrations}
            if len(registrations) != 1 or scopes != {str(beneficiary.state_code).upper()}:
                raise ExemptionReviewRequiredError(
                    "MLA/MLC exemption requires exactly one verified FASTag in the beneficiary state"
                )

    def _resolve_tariff(self, trip: Trip, vehicle: Vehicle, charge_date: date) -> Tariff:
        return self.tariff_repository.resolve(trip, vehicle, charge_date)

    def _validate_tariff(
        self,
        trip: Trip,
        vehicle: Vehicle,
        tariff: Tariff,
        charge_date: date,
    ) -> None:
        if tariff is None:
            raise TariffNotFoundError("No applicable tariff found")

        if getattr(tariff, "effective_from", None) is not None:
            effective_from = tariff.effective_from
            effective_from = effective_from.date() if hasattr(effective_from, "date") else effective_from
            if effective_from > charge_date:
                raise TariffNotFoundError(
                    f"No tariff is effective on {charge_date.isoformat()}"
                )

        effective_to = getattr(tariff, "effective_to", None)
        if effective_to is not None:
            effective_to = effective_to.date() if hasattr(effective_to, "date") else effective_to
            if effective_to < charge_date:
                raise TariffNotFoundError(
                    f"No tariff is effective on {charge_date.isoformat()}"
                )

        tariff_vehicle_class = getattr(tariff, "vehicle_class", None)
        if tariff_vehicle_class is not None:
            actual_class = getattr(tariff_vehicle_class, "value", tariff_vehicle_class)
            vehicle_class = getattr(vehicle.vehicle_class, "value", vehicle.vehicle_class)
            if actual_class != vehicle_class:
                raise TariffNotFoundError("Tariff vehicle class does not match the vehicle")

        if getattr(trip, "segment_id", None) is not None:
            tariff_segment_id = getattr(tariff, "segment_id", None)
            if tariff_segment_id is not None and tariff_segment_id != trip.segment_id:
                raise TariffNotFoundError("Tariff segment does not match the trip")
        else:
            tariff_plaza_id = getattr(tariff, "plaza_id", None)
            if tariff_plaza_id is not None and tariff_plaza_id != trip.entry_plaza_id:
                raise TariffNotFoundError("Tariff plaza does not match the trip")

        if not getattr(tariff, "currency", None):
            raise MissingTollDataError("tariff.currency is required")

    def _compute_base_amount(self, trip: Trip, tariff: Tariff) -> Decimal:
        return self.base_charge_calculator.calculate(trip, tariff)

    def _return_trip_discount(
        self, trip: Trip, vehicle: Vehicle, tariff: Tariff, base_amount: Decimal, charge_time: datetime
    ) -> dict | None:
        return ReturnTripDiscountRule(self.tariff_repository).apply(
            trip, vehicle, tariff, base_amount, charge_time
        )

    def _local_resident_discount(
        self, trip: Trip, vehicle: Vehicle, tariff: Tariff, base_amount: Decimal
    ) -> dict | None:
        return LocalResidentDiscountRule(self.tariff_repository).apply(
            trip, vehicle, tariff, base_amount, trip.exit_time or trip.entry_time
        )

    def _night_surcharge(self, tariff: Tariff, base_amount: Decimal, charge_time: datetime) -> dict | None:
        return NightSurchargeRule().apply(None, None, tariff, base_amount, charge_time)