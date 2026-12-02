"""Reading profile per meter (feature 019).

One optional row per meter: how to recognise the meter on a photo, how to read its
display, and the display format (digits, decimals, register). Meters without a row
keep the generic reading prompt.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meter_reading_profiles",
        sa.Column("meter_id", sa.Uuid(), sa.ForeignKey("meters.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("recognition", sa.Text(), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("digits", sa.Integer(), nullable=True),
        sa.Column("decimals", sa.Integer(), nullable=True),
        sa.Column("register", sa.String(16), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("meter_reading_profiles")
