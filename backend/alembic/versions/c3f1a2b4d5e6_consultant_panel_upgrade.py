"""consultant panel upgrade

Revision ID: c3f1a2b4d5e6
Revises: d44d32a94ff1
Create Date: 2026-12-06 19:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c3f1a2b4d5e6'
down_revision: Union[str, None] = 'd44d32a94ff1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('parent_contact_requests') as batch_op:
        batch_op.add_column(sa.Column('priority', sa.String(length=20), nullable=False, server_default='normal'))
        batch_op.add_column(sa.Column('follow_up_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('internal_notes', sa.Text(), nullable=True))

    with op.batch_alter_table('consultant_profiles') as batch_op:
        batch_op.add_column(sa.Column('parent_can_view_study_minutes', sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column('parent_can_view_test_counts', sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column('parent_can_view_appointments', sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('consultant_profiles') as batch_op:
        batch_op.drop_column('parent_can_view_appointments')
        batch_op.drop_column('parent_can_view_test_counts')
        batch_op.drop_column('parent_can_view_study_minutes')

    with op.batch_alter_table('parent_contact_requests') as batch_op:
        batch_op.drop_column('internal_notes')
        batch_op.drop_column('follow_up_at')
        batch_op.drop_column('priority')
