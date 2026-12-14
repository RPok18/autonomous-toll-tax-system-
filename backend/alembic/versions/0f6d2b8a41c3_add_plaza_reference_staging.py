"""add non-billing plaza reference staging table

Revision ID: 0f6d2b8a41c3
Revises: a7b3c2d901ef
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0f6d2b8a41c3"
down_revision: Union[str, Sequence[str], None] = "a7b3c2d901ef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "plaza_references",
        sa.Column("plaza_reference_id", sa.String(length=80), nullable=False),
        sa.Column("source_name", sa.String(length=80), nullable=False),
        sa.Column("external_id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("state_name", sa.String(length=100), nullable=True),
        sa.Column("highway_number", sa.String(length=50), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=True),
        sa.Column("data_source", sa.String(length=30), nullable=True),
        sa.Column("data_confidence", sa.String(length=30), nullable=True),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("quality_issues", sa.JSON(), nullable=False),
        sa.Column("source_record", sa.JSON(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("plaza_reference_id"),
        sa.UniqueConstraint(
            "source_name",
            "external_id",
            name="uq_plaza_references_source_external",
        ),
    )


def downgrade() -> None:
    op.drop_table("plaza_references")
