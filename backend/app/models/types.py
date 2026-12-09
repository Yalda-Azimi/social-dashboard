"""Helpers for portable, value-backed SQLAlchemy enum columns."""
from __future__ import annotations

from enum import Enum

from sqlalchemy import Enum as SAEnum


def db_enum(enum_cls: type[Enum], name: str | None = None) -> SAEnum:
    """Store the *value* (not the Python member name) as VARCHAR.

    ``native_enum=False`` keeps PostgreSQL and SQLite schemas consistent and
    makes migrations simple.  Length 32 is enough for all platform enums.
    """
    return SAEnum(
        enum_cls,
        name=name or enum_cls.__name__.lower(),
        native_enum=False,
        length=40,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )
