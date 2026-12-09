"""Lightweight in-process scheduler for deadline jobs.

Uses APScheduler when available; falls back to a safe asyncio loop.
Jobs must be idempotent because catch-up runs on startup.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from app.core.database import SessionLocal
from app.services import deadline_service, settings_service

logger = logging.getLogger("edubridge.scheduler")

_scheduler = None
_fallback_task: asyncio.Task | None = None


def _run_deadline_job() -> None:
    db = SessionLocal()
    try:
        deadline_service.run_deadline_cycle(db)
    except Exception:
        logger.exception("Report deadline job failed")
        db.rollback()
    finally:
        db.close()


def _start_fallback_loop() -> None:
    async def _loop():
        # Run once at startup (catch-up), then sleep until next deadline.
        while True:
            _run_deadline_job()
            db = SessionLocal()
            try:
                next_run = deadline_service.next_deadline_after(db)
            finally:
                db.close()
            now = datetime.now(next_run.tzinfo)
            seconds = max(30.0, (next_run - now).total_seconds())
            await asyncio.sleep(seconds)

    global _fallback_task
    _fallback_task = asyncio.create_task(_loop())


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None or _fallback_task is not None:
        return
    tz_name = "Asia/Tehran"
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger

        db = SessionLocal()
        try:
            tz_name = settings_service.reporting_timezone(db)
            hour = int(settings_service.get_value(db, "report_submission_deadline_hour") or 3)
            minute = int(settings_service.get_value(db, "report_submission_deadline_minute") or 0)
        finally:
            db.close()
        _scheduler = AsyncIOScheduler(timezone=tz_name)
        _scheduler.add_job(
            _run_deadline_job,
            CronTrigger(hour=hour, minute=minute, timezone=tz_name),
            id="missing_report_deadline",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        _scheduler.start()
        # Catch-up missed runs on startup.
        _run_deadline_job()
        logger.info("APScheduler started for missing-report deadline at %02d:%02d %s", hour, minute, tz_name)
        return
    except Exception as exc:
        logger.warning("APScheduler unavailable (%s); using fallback loop.", exc)
        _start_fallback_loop()


def stop_scheduler() -> None:
    global _scheduler, _fallback_task
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None
    if _fallback_task is not None:
        _fallback_task.cancel()
        _fallback_task = None
