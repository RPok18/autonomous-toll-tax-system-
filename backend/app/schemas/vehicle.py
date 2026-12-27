from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import ExemptionType, LegacyExemptionType, VehicleClass
from app.anpr.reader import normalize_plate_number
from app.schemas.base import ORMBase
from app.schemas.transaction import TransactionRead




class VehicleCreate(BaseModel):
    plate_number: str | None = None
    registration_state: str | None = None
    vehicle_class: VehicleClass = VehicleClass.UNKNOWN
    balance: Decimal = Field(default=Decimal("0.00"), ge=0)
    fastag_id: str | None = None
    fastag_issuer_bank: str | None = None
    is_commercial: bool = False
    is_exempt: bool = False
    exemption_category: ExemptionType | None = None
    exemption_evidence_reference: str | None = Field(default=None, max_length=128)
    exemption_valid_from: date | None = None
    exemption_valid_until: date | None = None
    exemption_scope_state: str | None = Field(default=None, min_length=2, max_length=2)
    exemption_beneficiary_id: uuid.UUID | None = None
    is_blacklisted: bool = False

    @model_validator(mode="after")
    def apply_exemption_category(self):
        if self.exemption_category is not None:
            self.is_exempt = True
        if self.is_exempt:
            if self.exemption_category is None:
                raise ValueError("exemption_category is required for an exempt vehicle")
            if not self.exemption_evidence_reference or not self.exemption_evidence_reference.strip():
                raise ValueError("exemption_evidence_reference is required for an exempt vehicle")
            if (
                self.exemption_valid_from is not None
                and self.exemption_valid_until is not None
                and self.exemption_valid_until < self.exemption_valid_from
            ):
                raise ValueError("exemption_valid_until must be on or after exemption_valid_from")
            if self.exemption_category in (ExemptionType.MP, ExemptionType.MLA, ExemptionType.MLC):
                if self.fastag_id is None:
                    raise ValueError("fastag_id is required for MP, MLA, and MLC exemptions")
                if self.exemption_beneficiary_id is None:
                    raise ValueError("exemption_beneficiary_id is required for MP, MLA, and MLC exemptions")
                if not self.exemption_scope_state:
                    raise ValueError("exemption scope state is required for MP, MLA, and MLC exemptions")
            elif self.exemption_beneficiary_id is not None:
                raise ValueError("exemption_beneficiary_id is only valid for MP, MLA, and MLC exemptions")
        elif any(
            value is not None
            for value in (
                self.exemption_evidence_reference,
                self.exemption_valid_from,
                self.exemption_valid_until,
                self.exemption_scope_state,
                self.exemption_beneficiary_id,
            )
        ):
            raise ValueError("exemption details require an exemption_category")
        return self

    @field_validator("exemption_evidence_reference")
    @classmethod
    def normalize_evidence_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("exemption_scope_state")
    @classmethod
    def normalize_exemption_state(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", normalized):
            raise ValueError("state codes must contain exactly two letters")
        return normalized

    @field_validator("plate_number")
    @classmethod
    def normalize_plate(cls, value: str | None) -> str | None:
        return normalize_plate_number(value) if value is not None else None


class VehicleRead(ORMBase):
    vehicle_id: uuid.UUID
    plate_number: str | None
    registration_state: str | None
    vehicle_class: VehicleClass
    balance: Decimal
    fastag_id: str | None
    fastag_issuer_bank: str | None
    is_commercial: bool
    is_exempt: bool
    exemption_category: ExemptionType | LegacyExemptionType | None
    exemption_valid_from: date | None
    exemption_valid_until: date | None
    exemption_scope_state: str | None
    is_blacklisted: bool
    first_seen_at: datetime
    created_at: datetime
    updated_at: datetime


class TollChargeRequest(BaseModel):
    plate_number: str = Field(min_length=1, max_length=20)
    plaza_code: str = Field(min_length=1, max_length=20)
    lane_id: str = Field(default="AUTO", min_length=1, max_length=20)
    exemption_context_confirmed: bool = False

    @field_validator("plate_number")
    @classmethod
    def normalize_plate(cls, value: str) -> str:
        normalized = normalize_plate_number(value)
        if not normalized:
            raise ValueError("plate_number must contain letters or digits")
        return normalized

    @field_validator("plaza_code")
    @classmethod
    def normalize_plaza_code(cls, value: str) -> str:
        return value.strip().upper()


class TollChargeResponse(BaseModel):
    transaction: TransactionRead
    balance_after: Decimal


class ExemptionBeneficiaryCreate(BaseModel):
    exemption_category: ExemptionType
    state_code: str = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def require_elected_representative_category(self):
        if self.exemption_category not in (ExemptionType.MP, ExemptionType.MLA, ExemptionType.MLC):
            raise ValueError("beneficiary records are only for MP, MLA, or MLC exemptions")
        return self

    @field_validator("state_code")
    @classmethod
    def normalize_state_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", normalized):
            raise ValueError("state_code must contain exactly two letters")
        return normalized


class ExemptionBeneficiaryRead(ORMBase):
    exemption_beneficiary_id: uuid.UUID
    exemption_category: ExemptionType
    state_code: str
    created_at: datetime