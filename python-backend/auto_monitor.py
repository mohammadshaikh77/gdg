"""Channel monitor: fetches latest videos, clips them, uploads to YouTube."""
import os
import time
import threading
from pathlib import Path
from typing import Optional

import yt_dlp

from auto_db import (
    is_processed, insert_video, mark_uploaded, mark_failed,
    get_config, get_history,
)
from auto_uploader import upload_short, get_valid_access_token

WORK_DIR = Path("/tmp/clipforge_auto")
WORK_DIR.mkdir(parents=True, exist_ok=True)

# Live status dict — keyed by run timestamp
_status: dict = {"running": False, "last_run": None, "current": "", "log": []}
_lock = threading.Lock()


def get_status() -> dict:
    with _lock:
        return dict(_status)


def _log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    with _lock:
        _status["current"] = msg
        _status["log"] = ([f"[{ts}] {msg}"] + _status.get("log", []))[:50]
    print(f"[AutoMonitor] {msg}")


# ── Channel scraping ───────────────────────────────────────────────────────────

def _ydl_opts_flat() -> dict:
    base = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "playlistend": 5,
        "ignoreerrors": True,
    }
    cookies = Path(__file__).parent / "youtube_cookies.txt"
    if cookies.exists() and cookies.stat().st_size > 0:
        base["cookiefile"] = str(cookies)
    return base


def _clean_channel_url(channel_input: str) -> str:
    """Normalize any channel URL or handle to https://www.youtube.com/@handle/videos"""
    import urllib.parse
    url = channel_input.strip()
    if not url.startswith("http"):
        # bare handle like @ishowspeed or ishowspeed
        handle = url.lstrip("@")
        return f"https://www.youtube.com/@{handle}/videos"
    # Strip query params (e.g. ?si=...) and fragment
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/")
    # Ensure it ends with /videos
    if not path.endswith("/videos"):
        path = path + "/videos"
    return urllib.parse.urlunparse(("https", "www.youtube.com", path, "", "", ""))


def get_channel_latest(channel_input: str, max_videos: int = 5) -> list[dict]:
    """Return up to max_videos recent video entries from a channel URL or handle."""
    url = _clean_channel_url(channel_input)
    _log(f"Fetching videos from: {url}")

    opts = _ydl_opts_flat()
    opts["playlistend"] = max_videos
    videos = []

    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
            if not info:
                return []
            entries = info.get("entries", []) or []
            channel_name = info.get("channel") or info.get("uploader") or url
            for e in entries:
                if not e or not e.get("id"):
                    continue
                dur = e.get("duration") or 0
                if dur < 60:      # skip existing Shorts / very short clips
                    continue
                if dur > 900:     # skip videos >15 min (too slow for Whisper without GPU)
                    continue
                videos.append({
                    "id":      e["id"],
                    "url":     f"https://www.youtube.com/watch?v={e['id']}",
                    "title":   e.get("title", "Untitled"),
                    "channel": channel_name,
                    "channel_url": url,
                    "duration": dur,
                })
        except Exception as exc:
            _log(f"Channel fetch error for {url}: {exc}")

    return videos


# ── Download & clip ────────────────────────────────────────────────────────────

def _download_video(video_url: str, dest_dir: Path) -> Optional[Path]:
    """Download video to dest_dir, return path or None on failure."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": str(dest_dir / "source.%(ext)s"),
        "merge_output_format": "mp4",
        "ignoreerrors": False,
        "noplaylist": True,
        "player_client": ["android_vr", "android", "web"],
    }
    cookies = Path(__file__).parent / "youtube_cookies.txt"
    if cookies.exists() and cookies.stat().st_size > 0:
        opts["cookiefile"] = str(cookies)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([video_url])
        candidates = list(dest_dir.glob("source.*"))
        mp4s = [p for p in candidates if p.suffix == ".mp4"]
        return mp4s[0] if mp4s else (candidates[0] if candidates else None)
    except Exception as exc:
        _log(f"Download failed for {video_url}: {exc}")
        return None


def _clip_video(source_path: Path, job_dir: Path, video_title: str, jobs_dict: dict, job_id: str) -> list[Path]:
    """Run the existing ClipForge processor on source_path. Returns list of Short mp4 paths."""
    import threading
    from processor import process_video

    exc_holder: list = []

    def _run():
        try:
            process_video(job_id, "file", str(source_path), jobs_dict)
        except Exception as e:
            exc_holder.append(e)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=600)  # 10-minute hard timeout

    if t.is_alive():
        _log("Clipping timed out after 10 minutes — skipping.")
        return []
    if exc_holder:
        _log(f"Clipping error: {exc_holder[0]}")
        return []

    # Collect output clips — processor writes to its own WORK_DIR, not /tmp/clipforge
    from processor import WORK_DIR as PROC_WORK_DIR
    clips = []
    job = jobs_dict.get(job_id, {})
    _log(f"Clip job status: {job.get('status')} | clips in dict: {len(job.get('clips', []))}")
    for clip in job.get("clips", []):
        fname = clip.get("filename", "")
        p = PROC_WORK_DIR / job_id / fname
        if p.exists() and p.stat().st_size > 100_000:
            clips.append(p)
        else:
            _log(f"Clip file missing or too small: {p}")
    return clips


# ── Main automation run ────────────────────────────────────────────────────────

def run_automation(test_mode: bool = False) -> dict:
    """Main entry point called by the scheduler (or manually from API)."""
    with _lock:
        if _status.get("running"):
            return {"error": "Already running"}
        _status["running"] = True
        _status["log"] = []

    stats = {"videos_found": 0, "clips_made": 0, "uploads_ok": 0, "uploads_fail": 0}

    try:
        cfg = get_config()
        channels: list[str] = cfg.get("source_channels", [])
        max_per_run: int = cfg.get("max_per_run", 2)
        title_tpl: str = cfg.get("short_title_tpl", "{title} #shorts #viral")
        tags: list[str] = cfg.get("tags", ["shorts", "viral", "fyp"])

        if not channels:
            _log("No source channels configured.")
            return {"error": "No source channels"}

        if not get_valid_access_token() and not test_mode:
            _log("YouTube not connected. Skipping upload step.")

        _log(f"Scanning {len(channels)} channel(s)…")
        new_videos: list[dict] = []

        for ch in channels:
            _log(f"Checking channel: {ch}")
            vids = get_channel_latest(ch, max_videos=5)
            for v in vids:
                if not is_processed(v["id"]):
                    new_videos.append(v)
                    if len(new_videos) >= max_per_run:
                        break
            if len(new_videos) >= max_per_run:
                break

        stats["videos_found"] = len(new_videos)
        _log(f"Found {len(new_videos)} new video(s) to process.")

        if not new_videos:
            _log("Nothing new. Automation done.")
            return stats

        jobs_dict: dict = {}

        for v in new_videos[:max_per_run]:
            vid_id    = v["id"]
            vid_url   = v["url"]
            vid_title = v["title"]
            channel   = v["channel"]
            ch_url    = v["channel_url"]
            job_id    = f"auto_{vid_id[:8]}"

            try:
                _log(f"Processing: {vid_title[:60]}")
                insert_video(vid_id, vid_url, ch_url, channel, vid_title)

                # 1 — Download
                job_dir = WORK_DIR / job_id
                job_dir.mkdir(parents=True, exist_ok=True)
                _log(f"Downloading: {vid_url}")
                src = _download_video(vid_url, job_dir)
                if not src:
                    mark_failed(vid_id, "Download failed")
                    stats["uploads_fail"] += 1
                    continue

                # 2 — Clip to Shorts
                _log(f"Clipping: {vid_title[:40]}")
                jobs_dict[job_id] = {
                    "id": job_id, "status": "pending", "progress": 0,
                    "message": "Starting…", "clips": [], "error": None,
                }
                short_paths = _clip_video(src, job_dir, vid_title, jobs_dict, job_id)
                if not short_paths:
                    mark_failed(vid_id, "Clipping produced no output")
                    stats["uploads_fail"] += 1
                    _log("Clipping failed — no shorts produced.")
                    continue
            except Exception as ex:
                _log(f"Unexpected error processing {vid_title[:40]}: {ex}")
                mark_failed(vid_id, str(ex)[:200])
                stats["uploads_fail"] += 1
                continue

            stats["clips_made"] += len(short_paths)
            _log(f"Created {len(short_paths)} short(s).")

            # 3 — Upload best clip (highest score)
            if test_mode:
                _log("[TEST MODE] Skipping YouTube upload.")
                mark_failed(vid_id, "test_mode_no_upload")
                continue

            access_token = get_valid_access_token()
            if not access_token:
                _log("No YouTube token — skipping upload.")
                mark_failed(vid_id, "No YouTube token")
                stats["uploads_fail"] += 1
                continue

            # Upload the first Short (highest viral score comes first from processor)
            short = short_paths[0]
            upload_title = title_tpl.format(
                title=vid_title[:60],
                channel=channel,
            ).strip()[:100]
            desc = (
                f"Auto-clipped from: {vid_title}\n"
                f"Original channel: {channel}\n"
                f"Made with ClipForge AI\n\n#Shorts #Viral"
            )
            _log(f"Uploading to YouTube: {upload_title}")
            result = upload_short(short, upload_title, desc, tags)

            if result.get("ok"):
                yt_url = result.get("url", "")
                yt_vid = result.get("video_id", "")
                mark_uploaded(vid_id, str(short), yt_url, yt_vid)
                stats["uploads_ok"] += 1
                _log(f"Uploaded: {yt_url}")
            else:
                err = result.get("error", "Unknown error")
                mark_failed(vid_id, err)
                stats["uploads_fail"] += 1
                _log(f"Upload failed: {err}")

        _log(f"Run complete — {stats['uploads_ok']} uploaded, {stats['uploads_fail']} failed.")

    except Exception as exc:
        _log(f"Automation error: {exc}")
        stats["error"] = str(exc)
    finally:
        with _lock:
            _status["running"] = False
            _status["last_run"] = int(time.time())

    return stats
