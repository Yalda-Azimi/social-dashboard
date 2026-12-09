"""Role-specific dashboards."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_consultant, require_parent, require_student
from app.core.errors import ForbiddenError
from app.models import Role, User
from app.schemas.dashboards import (
    AdminDashboardOut,
    ConsultantDashboardOut,
    ParentDashboardOut,
    StudentDashboardOut,
)
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Dashboards"])


@router.get(
    "/consultant",
    response_model=ConsultantDashboardOut,
    summary="Consultant home dashboard",
)
def consultant_dashboard(
    user: User = Depends(require_consultant), db: Session = Depends(get_db)
):
    return dashboard_service.consultant_dashboard(db, user)


@router.get(
    "/student",
    response_model=StudentDashboardOut,
    summary="Student home dashboard",
)
def student_dashboard(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return dashboard_service.student_dashboard(db, user)


@router.get(
    "/parent",
    response_model=ParentDashboardOut,
    summary="Parent home dashboard",
)
def parent_dashboard(
    student_id: uuid.UUID | None = None,
    user: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    return dashboard_service.parent_dashboard(db, user, student_id=student_id)


@router.get(
    "/admin",
    response_model=AdminDashboardOut,
    summary="Administrator home dashboard",
)
def admin_dashboard(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return dashboard_service.admin_dashboard(db, user)


@router.get("/me", response_model=dict, summary="Dashboard for the current role")
def my_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.CONSULTANT:
        return dashboard_service.consultant_dashboard(db, user)
    if user.role == Role.STUDENT:
        return dashboard_service.student_dashboard(db, user)
    if user.role == Role.PARENT:
        return dashboard_service.parent_dashboard(db, user)
    if user.role == Role.ADMIN:
        return dashboard_service.admin_dashboard(db, user)
    raise ForbiddenError("Unknown role.")
