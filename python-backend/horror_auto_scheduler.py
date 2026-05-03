"""APScheduler-based daily job scheduler for Horror Auto Mode."""
import threading
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from horror_auto_db import get_horror_auto_config

_scheduler: BackgroundScheduler | None = None
_lock = threading.Lock()
JOB_ID = "horror_auto_daily"


def _run_job() -> None:
    cfg = get_horror_auto_config()
    if not cfg.get("enabled"):
        return
    from horror_auto_runner import run_horror_auto
    run_horror_auto()


def start_horror_scheduler() -> None:
    global _scheduler
    with _lock:
        if _scheduler and _scheduler.running:
            return
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()
        _apply_schedule()


def stop_horror_scheduler() -> None:
    global _scheduler
    with _lock:
        if _scheduler and _scheduler.running:
            _scheduler.shutdown(wait=False)
            _scheduler = None


def _apply_schedule() -> None:
    if not _scheduler:
        return
    cfg = get_horror_auto_config()
    hour    = cfg.get("schedule_hour", 15)
    minute  = cfg.get("schedule_minute", 0)
    days    = cfg.get("days_of_week", ["mon","tue","wed","thu","fri","sat","sun"])
    day_str = ",".join(days) if days else "mon-sun"

    try:
        _scheduler.remove_job(JOB_ID)
    except Exception:
        pass

    if cfg.get("enabled"):
        _scheduler.add_job(
            _run_job,
            trigger=CronTrigger(day_of_week=day_str, hour=hour, minute=minute),
            id=JOB_ID,
            replace_existing=True,
            misfire_grace_time=3600,
        )
        print(f"[HorrorScheduler] Job scheduled: {day_str} at {hour:02d}:{minute:02d} UTC")
    else:
        print("[HorrorScheduler] Horror auto mode disabled — no job scheduled.")


def horror_reschedule() -> None:
    with _lock:
        if _scheduler and _scheduler.running:
            _apply_schedule()


def horror_next_run_time() -> str | None:
    if not _scheduler:
        return None
    try:
        job = _scheduler.get_job(JOB_ID)
        if job and job.next_run_time:
            return job.next_run_time.isoformat()
    except Exception:
        pass
    return None
