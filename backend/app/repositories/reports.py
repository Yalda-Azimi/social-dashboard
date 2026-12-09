"""Database access for study reports."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import StudyReport


def get_report(db: Session, report_id: uuid.UUID) -> StudyReport | None:
    return db.scalar(
        select(StudyReport)
        .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
        .where(StudyReport.id == report_id)
    )


def get_for_student_date(db: Session, student_id: uuid.UUID, report_date: date) -> StudyReport | None:
    return db.scalar(
        select(StudyReport)
        .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
        .where(StudyReport.student_id == student_id, StudyReport.report_date == report_date)
    )


def reports_between(
    db: Session,
    student_ids: list[uuid.UUID],
    start: date,
    end: date,
) -> list[StudyReport]:
    if not student_ids:
        return []
    return list(
        db.scalars(
            select(StudyReport)
            .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
            .where(
                StudyReport.student_id.in_(student_ids),
                StudyReport.report_date >= start,
                StudyReport.report_date <= end,
            )
            .order_by(StudyReport.report_date, StudyReport.student_id)
        ).unique()
    )


def reports_for_student(
    db: Session,
    student_id: uuid.UUID,
    *,
    start: date | None = None,
    end: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[StudyReport], int]:
    filters = [StudyReport.student_id == student_id]
    if start:
        filters.append(StudyReport.report_date >= start)
    if end:
        filters.append(StudyReport.report_date <= end)
    total = db.scalar(select(func.count(StudyReport.id)).where(*filters)) or 0
    items = list(
        db.scalars(
            select(StudyReport)
            .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
            .where(*filters)
            .order_by(StudyReport.report_date.desc())
            .offset(offset)
            .limit(limit)
        ).unique()
    )
    return items, total


def recent_for_students(
    db: Session, student_ids: list[uuid.UUID], limit: int = 10
) -> list[StudyReport]:
    if not student_ids:
        return []
    return list(
        db.scalars(
            select(StudyReport)
            .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
            .where(StudyReport.student_id.in_(student_ids))
            .order_by(StudyReport.report_date.desc(), StudyReport.submitted_at.desc())
            .limit(limit)
        ).unique()
    )


def count_on_date(db: Session, report_date: date, student_ids: list[uuid.UUID]) -> int:
    if not student_ids:
        return 0
    return (
        db.scalar(
            select(func.count(StudyReport.id)).where(
                StudyReport.report_date == report_date, StudyReport.student_id.in_(student_ids)
            )
        )
        or 0
    )


def reports_on_date(db: Session, report_date: date, student_ids: list[uuid.UUID]) -> list[StudyReport]:
    if not student_ids:
        return []
    return list(
        db.scalars(
            select(StudyReport)
            .options(joinedload(StudyReport.student), selectinload(StudyReport.subjects))
            .where(
                StudyReport.report_date == report_date,
                StudyReport.student_id.in_(student_ids),
            )
        ).unique()
    )
