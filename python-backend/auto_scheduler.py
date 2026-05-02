"""APScheduler-based job scheduler for ClipForge automation."""
import threading
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from auto_db import get_config
from auto_monitor import run_automation

_scheduler: BackgroundScheduler | None = None
_lock = threading.Lock()
JOB_ID = "clipforge_auto"


def _run_job() -> None:
    """Wrapper called by APScheduler."""
    cfg = get_config()
    if not cfg.get("enabled"):
        return
    run_automation()


def start_scheduler() -> None:
    global _scheduler
    with _lock:
        if _scheduler and _scheduler.running:
            return
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()
        _apply_schedule()


def stop_scheduler() -> None:
    global _scheduler
    with _lock:
        if _scheduler and _scheduler.running:
            _scheduler.shutdown(wait=False)
            _scheduler = None


def _apply_schedule() -> None:
    """Read config and reschedule the cron job."""
    if not _scheduler:
        return
    cfg = get_config()
    hour   = cfg.get("schedule_hour", 15)
    minute = cfg.get("schedule_minute", 0)
    days   = cfg.get("days_of_week", ["mon","tue","wed","thu","fri","sat","sun"])
    day_str = ",".join(days) if days else "mon-sun"

    # Remove old job if exists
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
        print(f"[Scheduler] Job scheduled: {day_str} at {hour:02d}:{minute:02d} UTC")
    else:
        print("[Scheduler] Automation disabled — no job scheduled.")


def reschedule() -> None:
    """Call this after saving config changes."""
    with _lock:
        if _scheduler and _scheduler.running:
            _apply_schedule()


def next_run_time() -> str | None:
    """Return ISO timestamp of next scheduled run, or None."""
    if not _scheduler:
        return None
    try:
        job = _scheduler.get_job(JOB_ID)
        if job and job.next_run_time:
            return job.next_run_time.isoformat()
    except Exception:
        pass
    return None
