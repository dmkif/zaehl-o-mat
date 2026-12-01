"""Operator confirmed a delivery amount that does not fit the readings (feature 018).

Adds ``oil_deliveries.amount_confirmed`` (boolean, default false). Existing deliveries
start unconfirmed, so an implausible amount is shown once and can be corrected or accepted.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "oil_deliveries",
        sa.Column("amount_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    with op.batch_alter_table("oil_deliveries") as batch:
        batch.drop_column("amount_confirmed")
