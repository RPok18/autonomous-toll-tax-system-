import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.database import Base


class ExemptionBeneficiary(Base):
    __tablename__ = "exemption_beneficiaries"

    exemption_beneficiary_id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exemption_category = Column(String(16), nullable=False)
    state_code = Column(String(2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        CheckConstraint(
            "exemption_category IN ('mp', 'mla', 'mlc')",
            name="ck_exemption_beneficiaries_category",
        ),
    )
