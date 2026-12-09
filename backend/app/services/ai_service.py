"""Modular AI-assistance layer with a deterministic, fully offline fallback.

The scheduler is never delegated to AI.  These helpers only produce advisory
text; callers must still use the deterministic scheduling service for changes.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone

import httpx

from app.core.config import settings
from app.core.time import now_utc, week_bounds
from app.models import Role, StudyReport, User
from app.services import analytics_service, settings_service

DISCLAIMER_AI = (
    "AI-generated advisory content. Review before sharing. It does not change "
    "appointments, grades, or any platform record."
)
DISCLAIMER_RULE_BASED = (
    "Automatically generated from recorded study data using rule-based summaries. "
    "Not an AI model; verify details before sharing."
)


def _minutes_label(minutes: int) -> str:
    hours, remainder = divmod(max(0, minutes), 60)
    if hours and remainder:
        return f"{hours}h {remainder}m"
    if hours:
        return f"{hours}h"
    return f"{remainder}m"


def _report_context(report: StudyReport) -> dict:
    subjects = [
        {"subject": subject.subject_name, "minutes": subject.minutes}
        for subject in report.subjects
    ]
    return {
        "student_name": report.student.full_name if report.student else "Student",
        "report_date": report.report_date.isoformat(),
        "study_minutes": report.study_minutes,
        "multiple_choice_count": report.multiple_choice_count,
        "descriptive_count": report.descriptive_count,
        "subjects": subjects,
        "has_notes": bool(report.notes),
    }


def _report_deterministic(report: StudyReport) -> dict:
    context = _report_context(report)
    subject_text = ""
    if context["subjects"]:
        subject_text = " Subject time: " + ", ".join(
            f"{item['subject']} {_minutes_label(item['minutes'])}"
            for item in context["subjects"]
        )
    summary = (
        f"On {context['report_date']}, {context['student_name']} studied "
        f"{_minutes_label(context['study_minutes'])}, completed "
        f"{context['multiple_choice_count']} multiple-choice and "
        f"{context['descriptive_count']} descriptive questions.{subject_text}"
    )
    highlights = [
        f"Total study time: {_minutes_label(report.study_minutes)}",
        f"Practice volume: {report.multiple_choice_count + report.descriptive_count} questions",
    ]
    if report.subjects:
        top = max(report.subjects, key=lambda item: item.minutes)
        highlights.append(f"Largest subject block: {top.subject_name} ({_minutes_label(top.minutes)})")
    if not report.notes:
        highlights.append("No student notes were included.")

    suggestions = []
    if report.study_minutes < 60:
        suggestions.append("Consider a slightly longer focused study block and a short review.")
    if report.multiple_choice_count < 10 and report.descriptive_count < 2:
        suggestions.append("Add a small practice set to reinforce today's material.")
    if not report.subjects:
        suggestions.append("Breaking study time down by subject will make trends more useful.")
    if report.study_minutes >= 180:
        suggestions.append("Check in about rest and balance after a high-volume study day.")
    if not suggestions:
        suggestions.append("Keep the current routine; the report shows consistent daily effort.")

    return {
        "summary": summary,
        "highlights": highlights,
        "suggestions": suggestions,
        "provider": "deterministic",
        "is_ai_generated": False,
        "disclaimer": DISCLAIMER_RULE_BASED,
    }


def _external_text(prompt: str) -> str | None:
    if settings.ai_provider != "openai_compatible" or not settings.ai_api_key:
        return None
    try:
        response = httpx.post(
            f"{settings.ai_base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.ai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.ai_model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You summarize educational study data for a consultant. "
                            "Be factual, concise, and never invent data. Do not reveal "
                            "information beyond the supplied context."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 400,
            },
            timeout=settings.ai_timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def summarize_report(report: StudyReport) -> dict:
    base = _report_deterministic(report)
    if settings.ai_provider == "openai_compatible" and settings.ai_api_key:
        prompt = (
            "Summarize this daily study report in 2–3 sentences and list at most three "
            "actionable suggestions for the consultant. Return JSON with keys summary "
            "(string), highlights (array of strings), suggestions (array of strings).\n"
            + json.dumps(_report_context(report), ensure_ascii=False)
        )
        text = _external_text(prompt)
        if text:
            try:
                parsed = json.loads(text.strip().strip("`").removeprefix("json").strip())
                return {
                    "summary": str(parsed.get("summary") or base["summary"]),
                    "highlights": [str(item) for item in parsed.get("highlights", [])][:5]
                    or base["highlights"],
                    "suggestions": [str(item) for item in parsed.get("suggestions", [])][:5]
                    or base["suggestions"],
                    "provider": f"{settings.ai_provider}:{settings.ai_model}",
                    "is_ai_generated": True,
                    "disclaimer": DISCLAIMER_AI,
                }
            except (ValueError, TypeError):
                base["summary"] = text
                base["provider"] = f"{settings.ai_provider}:{settings.ai_model}"
                base["is_ai_generated"] = True
                base["disclaimer"] = DISCLAIMER_AI
                return base
    return base


def summarize_week(
    db,
    student: User,
    *,
    week_start: date | None = None,
    include_suggestions: bool = True,
) -> dict:
    context = analytics_service.week_context(db, week_start_date=week_start)
    if week_start is None:
        context = analytics_service.week_context(db)
    weekly = analytics_service.student_weekly(
        db, student, week_start_date=context["week_start"]
    )
    summary_data = weekly["summary"]
    missing_dates = [day.isoformat() for day in weekly["missing_report_dates"]]
    days_text = (
        f"{summary_data['submitted_count']} of {summary_data['expected_count']} expected daily reports "
        f"were submitted between {weekly['week_start'].isoformat()} and {weekly['week_end'].isoformat()}."
    )
    if missing_dates:
        days_text += " Missing: " + ", ".join(missing_dates) + "."
    summary = (
        f"{student.full_name}: {days_text} Total recorded study time was "
        f"{_minutes_label(summary_data['study_minutes'])}, with "
        f"{summary_data['multiple_choice_count']} multiple-choice and "
        f"{summary_data['descriptive_count']} descriptive questions completed."
    )
    highlights = [
        f"Submitted reports: {summary_data['submitted_count']}/{summary_data['expected_count']}",
        f"Missing reports: {summary_data['missing_count']}",
        f"Study time: {_minutes_label(summary_data['study_minutes'])}",
    ]
    if summary_data["average_minutes_per_submitted_day"] is not None:
        highlights.append(
            f"Average per submitted day: {_minutes_label(int(summary_data['average_minutes_per_submitted_day']))}"
        )
    suggestions = []
    if include_suggestions:
        if summary_data["missing_count"] >= 2:
            suggestions.append("Follow up on the missing reports; do not interpret them as zero study.")
        if summary_data["submitted_count"] and summary_data["study_minutes"] / summary_data["submitted_count"] < 60:
            suggestions.append("Discuss a realistic daily study plan with the student.")
        if summary_data["multiple_choice_count"] == 0:
            suggestions.append("Ask whether practice questions were omitted from the reports.")
        if not suggestions:
            suggestions.append("Review the strongest subject and replicate that routine next week.")

    result = {
        "summary": summary,
        "highlights": highlights,
        "suggestions": suggestions,
        "provider": "deterministic",
        "is_ai_generated": False,
        "disclaimer": DISCLAIMER_RULE_BASED,
        "context": {
            "week_start": context["week_start"].isoformat(),
            "week_end": context["week_end"].isoformat(),
            "missing_dates": missing_dates,
            "submitted_count": summary_data["submitted_count"],
            "expected_count": summary_data["expected_count"],
        },
    }
    if settings.ai_provider == "openai_compatible" and settings.ai_api_key:
        prompt = (
            "Create a weekly advisor summary for a consultant. Use only this JSON. "
            "Missing reports must not be treated as zero study time. Return JSON with "
            "summary, highlights (array), suggestions (array).\n"
            + json.dumps(
                {
                    "student": student.full_name,
                    "week": result["context"],
                    "study_minutes": summary_data["study_minutes"],
                    "multiple_choice": summary_data["multiple_choice_count"],
                    "descriptive": summary_data["descriptive_count"],
                },
                ensure_ascii=False,
            )
        )
        text = _external_text(prompt)
        if text:
            try:
                parsed = json.loads(text.strip().strip("`").removeprefix("json").strip())
                result["summary"] = str(parsed.get("summary") or result["summary"])
                result["highlights"] = [str(item) for item in parsed.get("highlights", [])][:6] or result["highlights"]
                result["suggestions"] = [str(item) for item in parsed.get("suggestions", [])][:6] or result["suggestions"]
                result["provider"] = f"{settings.ai_provider}:{settings.ai_model}"
                result["is_ai_generated"] = True
                result["disclaimer"] = DISCLAIMER_AI
            except (ValueError, TypeError):
                result["summary"] = text
                result["provider"] = f"{settings.ai_provider}:{settings.ai_model}"
                result["is_ai_generated"] = True
                result["disclaimer"] = DISCLAIMER_AI
    return result


def availability() -> dict:
    return settings_service.ai_status()
