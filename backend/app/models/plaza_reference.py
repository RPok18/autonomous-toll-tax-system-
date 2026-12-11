from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, JSON, Numeric, String, Text, UniqueConstraint

from app.database import Base


class PlazaReference(Base):
    """Imported plaza source data pending review and mapping to operational records."""

    __tablename__ = "plaza_references"

    plaza_reference_id = Column(String(80), primary_key=True)
    source_name = Column(String(80), nullable=False)
    external_id = Column(String(80), nullable=False)
    name = Column(Text)
    state_name = Column(String(100))
    highway_number = Column(String(50))
    latitude = Column(Numeric(10, 7))
    longitude = Column(Numeric(10, 7))
    active = Column(Boolean)
    data_source = Column(String(30))
    data_confidence = Column(String(30))
    source_updated_at = Column(DateTime(timezone=True))
    quality_issues = Column(JSON, nullable=False, default=list)
    source_record = Column(JSON, nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("source_name", "external_id", name="uq_plaza_references_source_external"),
    )
