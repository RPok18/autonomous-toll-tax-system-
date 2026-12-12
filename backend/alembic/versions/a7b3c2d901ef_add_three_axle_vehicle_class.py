"""add three-axle vehicle class

Revision ID: a7b3c2d901ef
Revises: 4c1a9f2d7e60
"""
from typing import Sequence, Union

from alembic import op


revision: str = "a7b3c2d901ef"
down_revision: Union[str, Sequence[str], None] = "4c1a9f2d7e60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE vehicle_class ADD VALUE IF NOT EXISTS 'three_axle'")


def downgrade() -> None:
    # PostgreSQL does not support removing an enum value in place.
    pass
