"""add scoped vehicle exemptions

Revision ID: c3e9a1f7b642
Revises: f1a6c2d8e904
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c3e9a1f7b642"
down_revision: Union[str, Sequence[str], None] = "f1a6c2d8e904"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exemption_beneficiaries",
        sa.Column(
            "exemption_beneficiary_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),
        sa.Column("exemption_category", sa.String(length=16), nullable=False),
        sa.Column("state_code", sa.String(length=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "exemption_category IN ('mp', 'mla', 'mlc')",
            name="ck_exemption_beneficiaries_category",
        ),
    )
    op.alter_column(
        "vehicles",
        "exemption_category",
        existing_type=sa.String(length=32),
        type_=sa.String(length=64),
        existing_nullable=True,
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_evidence_reference", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_verified_by", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_valid_from", sa.Date(), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_valid_until", sa.Date(), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_scope_state", sa.String(length=2), nullable=True),
    )
    op.add_column(
        "vehicles",
        sa.Column("exemption_beneficiary_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_vehicles_exemption_beneficiary_id",
        "vehicles",
        "exemption_beneficiaries",
        ["exemption_beneficiary_id"],
        ["exemption_beneficiary_id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_vehicles_exemption_beneficiary",
        "vehicles",
        ["exemption_beneficiary_id", "exemption_category", "is_exempt"],
    )


def downgrade() -> None:
    op.drop_index("ix_vehicles_exemption_beneficiary", table_name="vehicles")
    op.drop_constraint("fk_vehicles_exemption_beneficiary_id", "vehicles", type_="foreignkey")
    op.drop_column("vehicles", "exemption_beneficiary_id")
    op.drop_column("vehicles", "exemption_scope_state")
    op.drop_column("vehicles", "exemption_valid_until")
    op.drop_column("vehicles", "exemption_valid_from")
    op.drop_column("vehicles", "exemption_verified_by")
    op.drop_column("vehicles", "exemption_verified_at")
    op.drop_column("vehicles", "exemption_evidence_reference")
    op.alter_column(
        "vehicles",
        "exemption_category",
        existing_type=sa.String(length=64),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
    op.drop_table("exemption_beneficiaries")
