"""invitation-based authentication, recovery codes and username login

Revision ID: f1a2b3c4d5e6
Revises: e7a1b2c3d4f5
Create Date: 2026-12-07 23:30:00.000000

This migration is additive and preserves all existing users and data:
* adds ``users.username`` and backfills it from the existing email local part,
* makes ``users.email`` optional (it is no longer a login requirement),
* adds ``must_change_password`` / ``password_changed_at``,
* creates ``invitations`` and ``recovery_codes``.

Rollback instructions are in docs/AUTHENTICATION_AND_ENROLLMENT.md.
"""
from __future__ import annotations

import re
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "e7a1b2c3d4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _username_base(email: str | None, user_id) -> str:
    candidate = (email or "").split("@")[0].lower()
    candidate = re.sub(r"[^a-z0-9_.-]", "", candidate)
    if not candidate or not candidate[0].isalnum():
        candidate = "user"
    if len(candidate) < 3:
        suffix = str(user_id).replace("-", "")[:6]
        candidate = f"{candidate}{suffix}"
    return candidate[:40]


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("username", sa.String(length=60), nullable=True))
        batch_op.add_column(
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)
        )

    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, email FROM users")).fetchall()
    used: set[str] = set()
    for row in rows:
        user_id = row[0]
        email = row[1]
        base = _username_base(email, user_id)
        candidate = base
        counter = 1
        while candidate in used:
            counter += 1
            suffix = f"-{counter}"
            candidate = f"{base[: 40 - len(suffix)]}{suffix}"
        used.add(candidate)
        bind.execute(
            sa.text("UPDATE users SET username = :username WHERE id = :user_id"),
            {"username": candidate, "user_id": user_id},
        )

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("username", existing_type=sa.String(length=60), nullable=False)
        batch_op.alter_column(
            "email", existing_type=sa.String(length=255), nullable=True
        )
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)

    op.create_table(
        "invitations",
        sa.Column("institute_id", sa.Uuid(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "student_enrollment",
                "parent_enrollment",
                "parent_link",
                "password_reset",
                name="invitationtype",
                native_enum=False,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "consultant",
                "student",
                "parent",
                "admin",
                name="role",
                native_enum=False,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("full_name", sa.String(length=150), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("consultant_id", sa.Uuid(), nullable=True),
        sa.Column("grade_level", sa.String(length=60), nullable=True),
        sa.Column("school", sa.String(length=150), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("max_uses", sa.Integer(), nullable=False),
        sa.Column("used_count", sa.Integer(), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["consultant_id"],
            ["users.id"],
            name=op.f("fk_invitations_consultant_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_invitations_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["institute_id"],
            ["institutes.id"],
            name=op.f("fk_invitations_institute_id_institutes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["users.id"],
            name=op.f("fk_invitations_parent_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_invitations_student_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            name=op.f("fk_invitations_target_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
    )
    op.create_index(op.f("ix_invitations_code_hash"), "invitations", ["code_hash"], unique=True)
    op.create_index(
        "ix_invitations_type_active", "invitations", ["type", "revoked_at", "expires_at"], unique=False
    )
    op.create_index("ix_invitations_student", "invitations", ["student_id"], unique=False)
    op.create_index(
        "ix_invitations_created_by", "invitations", ["created_by_id", "created_at"], unique=False
    )

    op.create_table(
        "recovery_codes",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_recovery_codes_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_recovery_codes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_codes")),
    )
    op.create_index(op.f("ix_recovery_codes_code_hash"), "recovery_codes", ["code_hash"], unique=True)
    op.create_index(
        "ix_recovery_codes_user_active", "recovery_codes", ["user_id", "used_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_recovery_codes_user_active", table_name="recovery_codes")
    op.drop_index(op.f("ix_recovery_codes_code_hash"), table_name="recovery_codes")
    op.drop_table("recovery_codes")

    op.drop_index("ix_invitations_created_by", table_name="invitations")
    op.drop_index("ix_invitations_student", table_name="invitations")
    op.drop_index("ix_invitations_type_active", table_name="invitations")
    op.drop_index(op.f("ix_invitations_code_hash"), table_name="invitations")
    op.drop_table("invitations")

    op.drop_index(op.f("ix_users_username"), table_name="users")
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "email", existing_type=sa.String(length=255), nullable=False
        )
        batch_op.drop_column("password_changed_at")
        batch_op.drop_column("must_change_password")
        batch_op.drop_column("username")
