"""add granular parent visibility columns to consultant profiles

Revision ID: a1b2c3d4e5f6
Revises: f1a2b3c4d5e6
Create Date: 2026-12-09 11:30:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f6"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # These columns were also added in c3f1a2b4d5e6; make this idempotent so
    # fresh/partially-migrated environments do not fail with DuplicateColumn.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {c["name"] for c in inspector.get_columns("consultant_profiles")}
    with op.batch_alter_table("consultant_profiles") as batch_op:
        if "parent_can_view_study_minutes" not in existing:
            batch_op.add_column(sa.Column("parent_can_view_study_minutes", sa.Boolean(), nullable=True))
        if "parent_can_view_test_counts" not in existing:
            batch_op.add_column(sa.Column("parent_can_view_test_counts", sa.Boolean(), nullable=True))
        if "parent_can_view_appointments" not in existing:
            batch_op.add_column(sa.Column("parent_can_view_appointments", sa.Boolean(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {c["name"] for c in inspector.get_columns("consultant_profiles")}
    with op.batch_alter_table("consultant_profiles") as batch_op:
        if "parent_can_view_appointments" in existing:
            batch_op.drop_column("parent_can_view_appointments")
        if "parent_can_view_test_counts" in existing:
            batch_op.drop_column("parent_can_view_test_counts")
        if "parent_can_view_study_minutes" in existing:
            batch_op.drop_column("parent_can_view_study_minutes")
