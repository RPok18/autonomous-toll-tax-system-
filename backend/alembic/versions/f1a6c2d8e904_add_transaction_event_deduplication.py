"""add transaction event deduplication

Revision ID: f1a6c2d8e904
Revises: d4e8f2a1b6c0
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a6c2d8e904"
down_revision: Union[str, Sequence[str], None] = ("d4e8f2a1b6c0", "0f6d2b8a41c3")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_transactions_trip_plaza_lane",
        "transactions",
        ["trip_id", "plaza_id", "lane_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_transactions_trip_plaza_lane", "transactions", type_="unique")
