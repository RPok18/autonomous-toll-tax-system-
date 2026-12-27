from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_action
from app.models.audit import AuditLog
from app.database import get_db
from app.api.deps import require_role
from app.models.enums import (
    ExceptionType,
    ExemptionType,
    IdentificationMethod,
    PaymentStatus,
    UserRole,
)
from app.models.exemption_beneficiary import ExemptionBeneficiary
from app.models.exception import ExceptionRecord
from app.models.plaza import Plaza
from app.models.trip import Trip
from app.models.vehicle import Vehicle
from app.schemas.transaction import TransactionRead
from app.schemas.vehicle import (
    TollChargeRequest,
    TollChargeResponse,
    VehicleCreate,
    VehicleRead,
    ExemptionBeneficiaryCreate,
    ExemptionBeneficiaryRead,
    normalize_plate_number,
)
from app.toll import (
    ExemptionReviewRequiredError,
    MissingTollDataError,
    TariffNotFoundError,
    TollCalculator,
)

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


def _log_failed_charge(
    db: Session,
    *,
    actor: str,
    plate_number: str,
    plaza_code: str,
    reason: str,
    amount: Decimal | None = None,
) -> None:
    db.add(
        AuditLog(
            actor=actor,
            action="charge_vehicle_toll_failed",
            resource_type="toll_charge",
            resource_id=plate_number,
            metadata_json={
                "plate_number": plate_number,
                "plaza_code": plaza_code,
                "amount_charged": str(amount) if amount is not None else None,
                "reason": reason,
            },
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


@router.post(
    "/exemption-beneficiaries",
    response_model=ExemptionBeneficiaryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN))],
)
def create_exemption_beneficiary(
    payload: ExemptionBeneficiaryCreate,
    db: Session = Depends(get_db),
    identity=Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN)),
) -> ExemptionBeneficiary:
    beneficiary = ExemptionBeneficiary(
        exemption_category=payload.exemption_category.value,
        state_code=payload.state_code,
    )
    db.add(beneficiary)
    db.commit()
    db.refresh(beneficiary)
    log_action(
        db,
        actor=str(identity.get("sub") or identity.get("username") or "unknown"),
        action="create_exemption_beneficiary",
        resource_type="exemption_beneficiary",
        resource_id=str(beneficiary.exemption_beneficiary_id),
        metadata={
            "exemption_category": beneficiary.exemption_category,
            "state_code": beneficiary.state_code,
        },
    )
    return beneficiary


@router.post(
    "",
    response_model=VehicleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN))],
)
def create_vehicle(
    payload: VehicleCreate,
    db: Session = Depends(get_db),
    identity=Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN)),
) -> Vehicle:
    values = payload.model_dump()
    if payload.is_exempt:
        verified_at = datetime.now(timezone.utc)
        if payload.exemption_valid_until and payload.exemption_valid_until < verified_at.date():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="An exemption cannot be enrolled with an expired validity date",
            )
        category = payload.exemption_category
        beneficiary_id = payload.exemption_beneficiary_id
        if category in (ExemptionType.MP, ExemptionType.MLA, ExemptionType.MLC):
            beneficiary = (
                db.query(ExemptionBeneficiary)
                .filter_by(exemption_beneficiary_id=beneficiary_id)
                .with_for_update()
                .first()
            )
            if beneficiary is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="A valid exemption beneficiary record is required",
                )
            if beneficiary.exemption_category != category.value or (
                category == ExemptionType.MP
                and payload.exemption_scope_state not in {"DL", beneficiary.state_code}
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Exemption category or scope does not match the beneficiary record",
                )
            if category in (ExemptionType.MLA, ExemptionType.MLC) and (
                payload.exemption_scope_state != beneficiary.state_code
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="MLA/MLC exemption scope must match the beneficiary state",
                )
            registrations = (
                db.query(Vehicle)
                .filter(
                    Vehicle.exemption_beneficiary_id == beneficiary_id,
                    Vehicle.exemption_category == category.value,
                    Vehicle.is_exempt.is_(True),
                    Vehicle.exemption_verified_at.isnot(None),
                    Vehicle.exemption_verified_by.isnot(None),
                    Vehicle.exemption_evidence_reference.isnot(None),
                )
                .all()
            )
            today = verified_at.date()
            registrations = [
                item
                for item in registrations
                if item.exemption_valid_until is None or item.exemption_valid_until >= today
            ]
            if category in (ExemptionType.MLA, ExemptionType.MLC) and registrations:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A beneficiary may have only one active MLA/MLC exempt FASTag",
                )
            if category == ExemptionType.MP:
                if len(registrations) >= 2:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="A beneficiary may have at most two active MP exempt FASTags",
                    )
                existing_scopes = {
                    str(item.exemption_scope_state).upper()
                    for item in registrations
                    if item.exemption_scope_state
                }
                if (
                    beneficiary.state_code != "DL"
                    and payload.exemption_scope_state in existing_scopes
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Each MP exempt FASTag must have a distinct state scope",
                    )
                if len(registrations) == 1:
                    scopes = existing_scopes | {payload.exemption_scope_state}
                    expected = {"DL", beneficiary.state_code}
                    if scopes != expected:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="The two MP exempt FASTags must cover Delhi and the constituency state",
                        )
        values["exemption_valid_from"] = payload.exemption_valid_from or verified_at.date()
        values["exemption_verified_at"] = verified_at
        values["exemption_verified_by"] = str(identity.get("sub") or identity.get("username") or "unknown")

    vehicle = Vehicle(**values)
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)

    log_action(
        db,
        actor=str(identity.get("sub")),
        action="create_vehicle",
        resource_type="vehicle",
        resource_id=str(vehicle.vehicle_id),
        metadata={
            "is_exempt": vehicle.is_exempt,
            "exemption_category": vehicle.exemption_category,
            "exemption_verified": vehicle.exemption_verified_at is not None,
        },
    )
    return vehicle


@router.get(
    "/{vehicle_id}",
    response_model=VehicleRead,
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN, UserRole.AUDITOR, UserRole.VIEWER))],
)
def get_vehicle(vehicle_id: uuid.UUID, db: Session = Depends(get_db)) -> Vehicle:
    vehicle = db.query(Vehicle).filter_by(vehicle_id=vehicle_id).first()
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


@router.get(
    "/by-plate/{plate_number}",
    response_model=VehicleRead,
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN, UserRole.AUDITOR, UserRole.VIEWER))],
)
def get_vehicle_by_plate(plate_number: str, db: Session = Depends(get_db)) -> Vehicle:
    vehicle = db.query(Vehicle).filter_by(plate_number=normalize_plate_number(plate_number)).first()
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


@router.post(
    "/charge",
    response_model=TollChargeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN))],
)
def charge_vehicle(
    payload: TollChargeRequest,
    db: Session = Depends(get_db),
    identity: dict = Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN)),
) -> TollChargeResponse:
    actor = str(identity.get("sub") or identity.get("username") or "unknown")
    vehicle = (
        db.query(Vehicle)
        .filter_by(plate_number=payload.plate_number)
        .with_for_update()
        .first()
    )
    if vehicle is None:
        _log_failed_charge(
            db,
            actor=actor,
            plate_number=payload.plate_number,
            plaza_code=payload.plaza_code,
            reason="Vehicle not found",
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    plaza = db.query(Plaza).filter_by(plaza_code=payload.plaza_code, is_active=True).first()
    if plaza is None:
        _log_failed_charge(
            db,
            actor=actor,
            plate_number=vehicle.plate_number,
            plaza_code=payload.plaza_code,
            reason="Toll plaza not found",
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Toll plaza not found")

    trip = Trip(
        vehicle_id=vehicle.vehicle_id,
        entry_plaza_id=plaza.plaza_id,
        entry_time=datetime.now(timezone.utc),
    )
    try:
        transaction = TollCalculator(db).calculate(
            trip,
            vehicle,
            lane_id=payload.lane_id,
            identification_method=IdentificationMethod.MANUAL,
            exemption_context_confirmed=payload.exemption_context_confirmed,
        )
    except ExemptionReviewRequiredError as exc:
        exception = ExceptionRecord(
            plaza_id=plaza.plaza_id,
            lane_id=payload.lane_id,
            exception_type=ExceptionType.POLICY_VIOLATION,
            details=f"Exemption review required for vehicle {vehicle.vehicle_id}: {exc}",
        )
        db.add(exception)
        db.commit()
        log_action(
            db,
            actor=actor,
            action="exemption_review_required",
            resource_type="exception",
            resource_id=str(exception.exception_id),
            metadata={
                "vehicle_id": str(vehicle.vehicle_id),
                "exemption_category": str(vehicle.exemption_category),
                "reason": str(exc),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Exemption requires manual review; no toll was charged.",
                "exception_id": str(exception.exception_id),
            },
        ) from exc
    except TariffNotFoundError as exc:
        _log_failed_charge(
            db,
            actor=actor,
            plate_number=vehicle.plate_number,
            plaza_code=payload.plaza_code,
            reason="No applicable tariff found",
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No applicable tariff found",
        ) from exc
    except MissingTollDataError as exc:
        _log_failed_charge(
            db,
            actor=actor,
            plate_number=vehicle.plate_number,
            plaza_code=payload.plaza_code,
            reason=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    amount = Decimal(transaction.amount_charged).quantize(Decimal("0.01"))
    is_waived = transaction.payment_status == PaymentStatus.WAIVED
    if is_waived and amount != Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Waived transactions must have a zero amount",
        )
    if not is_waived and vehicle.balance < amount:
        _log_failed_charge(
            db,
            actor=actor,
            plate_number=vehicle.plate_number,
            plaza_code=payload.plaza_code,
            amount=amount,
            reason="Insufficient balance",
        )
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient balance")

    if not is_waived:
        vehicle.balance -= amount
        transaction.payment_status = PaymentStatus.PAID
    transaction.balance_after_payment = vehicle.balance
    db.add(transaction)
    db.flush()

    db.add(
        AuditLog(
            actor=actor,
            action="charge_vehicle_toll",
            resource_type="transaction",
            resource_id=str(transaction.transaction_id),
            metadata_json={
                "plate_number": vehicle.plate_number,
                "amount_charged": str(amount),
                "balance_after": str(vehicle.balance),
                "is_exempt": bool(getattr(vehicle, "is_exempt", False)),
                "exemption_category": getattr(vehicle, "exemption_category", None),
                "exemption_context_confirmed": payload.exemption_context_confirmed,
            },
            created_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    db.refresh(transaction)

    return TollChargeResponse(
        transaction=TransactionRead.model_validate(transaction),
        balance_after=vehicle.balance,
    )


@router.get(
    "",
    response_model=list[VehicleRead],
    dependencies=[Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN, UserRole.AUDITOR, UserRole.VIEWER))],
)
def list_vehicles(
    plate_number: str | None = None,
    fastag_id: str | None = None,
    is_blacklisted: bool | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> list[Vehicle]:
    query = db.query(Vehicle)
    if plate_number is not None:
        query = query.filter_by(plate_number=plate_number)
    if fastag_id is not None:
        query = query.filter_by(fastag_id=fastag_id)
    if is_blacklisted is not None:
        query = query.filter_by(is_blacklisted=is_blacklisted)
    return query.order_by(Vehicle.created_at.desc()).limit(limit).all()