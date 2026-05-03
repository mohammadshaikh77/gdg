"""Horror Auto Mode runner — generates a horror short and uploads it to YouTube."""
import random
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from horror_auto_db import (
    get_horror_auto_config,
    insert_horror_run,
    update_horror_run,
)
from auto_uploader import get_valid_access_token, upload_short

# Shared in-memory status for live UI polling
_status: dict = {
    "running": False,
    "run_id": None,
    "topic": "",
    "phase": "",
    "progress": 0,
    "log": [],
    "last_run": None,
}
_lock = threading.Lock()

# Fallback topic pool if user hasn't configured any
DEFAULT_TOPICS = [
    "The Bunny Man",
    "Slender Man",
    "The Rake",
    "Jeff the Killer",
    "The Black Eyed Kids",
    "Skinwalker Ranch",
    "Haunted Hospital",
    "The Shadow People",
    "Room 1408",
    "The Midnight Man",
    "Smile Dog",
    "Ben Drowned",
    "The Hat Man",
    "Bloody Mary",
    "Robert the Doll",
]


def get_status() -> dict:
    with _lock:
        return dict(_status)


def _log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    with _lock:
        _status["phase"] = msg
        _status["log"] = ([f"[{ts}] {msg}"] + _status.get("log", []))[:60]
    print(f"[HorrorAuto] {msg}")


def _set_progress(pct: int) -> None:
    with _lock:
        _status["progress"] = pct


def _pick_topic(cfg: dict) -> str:
    topics = cfg.get("topics") or DEFAULT_TOPICS
    if not topics:
        topics = DEFAULT_TOPICS
    mode = cfg.get("topic_mode", "random")
    if mode == "random":
        return random.choice(topics)
    # sequential: pick one that hasn't been run recently
    from horror_auto_db import get_horror_auto_history
    history = get_horror_auto_history(limit=len(topics))
    used = {r["topic"] for r in history}
    unused = [t for t in topics if t not in used]
    if unused:
        return unused[0]
    return random.choice(topics)


def run_horror_auto(test_mode: bool = False) -> dict:
    """Main entry: pick topic → generate video → upload to YouTube."""
    with _lock:
        if _status.get("running"):
            return {"error": "Already running"}
        run_id = f"horror_auto_{uuid.uuid4().hex[:8]}"
        _status.update({
            "running": True,
            "run_id": run_id,
            "topic": "",
            "phase": "Starting…",
            "progress": 0,
            "log": [],
        })

    cfg = get_horror_auto_config()
    topic = _pick_topic(cfg)
    title_tpl = cfg.get("title_tpl", "{topic} - Horror Short #shorts #horror #scary")
    tags = cfg.get("tags", ["shorts", "horror", "scary"])

    with _lock:
        _status["topic"] = topic

    insert_horror_run(run_id, topic)
    _log(f"Topic selected: {topic}")

    try:
        # ── Step 1: Generate horror video via existing pipeline ──────────────
        _log("Generating horror script and video…")
        _set_progress(5)

        jobs: dict = {}
        jobs[run_id] = {
            "id": run_id,
            "status": "scripting",
            "progress": 5,
            "message": "Starting…",
            "scenes": [],
            "video_file": None,
            "error": None,
        }

        from horror_mode.horror_pipeline import run_horror
        import threading as _t

        exc_holder: list = []

        def _run_pipeline():
            try:
                run_horror(run_id, topic, jobs)
            except Exception as e:
                exc_holder.append(e)

        pipeline_thread = _t.Thread(target=_run_pipeline, daemon=True)
        pipeline_thread.start()

        # Poll the jobs dict to forward progress
        timeout = 1800  # 30-minute hard limit
        elapsed = 0
        while pipeline_thread.is_alive() and elapsed < timeout:
            time.sleep(3)
            elapsed += 3
            job_state = jobs.get(run_id, {})
            pipeline_progress = job_state.get("progress", 5)
            pipeline_msg = job_state.get("message", "")
            pipeline_status = job_state.get("status", "")

            # Map pipeline progress (0-100) to our 5-85 range
            mapped = 5 + int(pipeline_progress * 0.80)
            _set_progress(min(mapped, 85))
            if pipeline_msg:
                _log(f"{pipeline_status}: {pipeline_msg}")

            if pipeline_status in ("done", "error"):
                break

        pipeline_thread.join(timeout=10)

        if exc_holder:
            raise exc_holder[0]

        job_state = jobs.get(run_id, {})
        if job_state.get("status") == "error":
            raise RuntimeError(job_state.get("error") or "Pipeline failed")

        video_file_rel: Optional[str] = job_state.get("video_file")
        if not video_file_rel:
            raise RuntimeError("Pipeline finished but no video file produced.")

        # Resolve full path — pipeline stores relative to /tmp/clipforge_horror
        from horror_mode.horror_pipeline import WORK_DIR as HORROR_WORK_DIR
        video_path = HORROR_WORK_DIR / run_id / "horror_final.mp4"
        if not video_path.exists() or video_path.stat().st_size < 100_000:
            raise RuntimeError(f"Video file missing or too small: {video_path}")

        _log(f"Video generated: {video_path.name} ({video_path.stat().st_size // 1024} KB)")
        _set_progress(88)

        # ── Step 2: Upload to YouTube ────────────────────────────────────────
        if test_mode:
            _log("[TEST MODE] Skipping YouTube upload.")
            update_horror_run(run_id, "done_test", video_path=str(video_path))
            _set_progress(100)
            return {"ok": True, "run_id": run_id, "topic": topic, "test_mode": True}

        access_token = get_valid_access_token()
        if not access_token:
            _log("YouTube not connected — saving video locally only.")
            update_horror_run(run_id, "done_no_upload", video_path=str(video_path),
                              error_msg="YouTube not connected")
            _set_progress(100)
            return {"ok": True, "run_id": run_id, "topic": topic, "uploaded": False,
                    "note": "YouTube not connected. Connect YouTube in settings to auto-post."}

        _log("Uploading to YouTube Shorts…")
        _set_progress(90)

        upload_title = title_tpl.format(topic=topic).strip()[:100]
        description = (
            f"🎬 Today's Horror Short: {topic}\n\n"
            f"AI-generated horror narration, visuals, and voice.\n"
            f"Made with ClipForge AI\n\n"
            f"#Shorts #Horror #Scary #Creepy #Supernatural #HorrorShorts"
        )

        result = upload_short(video_path, upload_title, description, tags, category_id="22")

        if result.get("ok"):
            yt_url = result.get("url", "")
            yt_id = result.get("video_id", "")
            update_horror_run(run_id, "uploaded",
                              youtube_url=yt_url,
                              yt_video_id=yt_id,
                              video_path=str(video_path))
            _log(f"Uploaded! {yt_url}")
            _set_progress(100)
            return {"ok": True, "run_id": run_id, "topic": topic, "youtube_url": yt_url}
        else:
            err = result.get("error", "Unknown upload error")
            update_horror_run(run_id, "upload_failed",
                              video_path=str(video_path),
                              error_msg=err)
            _log(f"Upload failed: {err}")
            _set_progress(100)
            return {"ok": False, "run_id": run_id, "error": err}

    except Exception as exc:
        import traceback
        err_str = str(exc)
        _log(f"Error: {err_str}")
        update_horror_run(run_id, "error", error_msg=err_str[:500])
        _set_progress(0)
        return {"error": err_str}

    finally:
        with _lock:
            _status["running"] = False
            _status["last_run"] = int(time.time())
