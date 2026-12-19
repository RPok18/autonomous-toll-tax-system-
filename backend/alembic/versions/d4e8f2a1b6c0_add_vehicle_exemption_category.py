"""add vehicle exemption category

Revision ID: d4e8f2a1b6c0
Revises: b7d4e2f1c903
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e8f2a1b6c0"
down_revision: Union[str, Sequence[str], None] = "b7d4e2f1c903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column("exemption_category", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("vehicles", "exemption_category")
