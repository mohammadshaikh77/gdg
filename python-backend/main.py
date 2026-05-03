import os
import uuid
import threading
from pathlib import Path
from typing import Dict, Any, Optional, List

import asyncio
import httpx
import aiofiles
from fastapi import FastAPI, UploadFile, File, Form, Request, Query
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from processor import process_video, WORK_DIR
from documentary import run_documentary, WORK_DIR as DOC_DIR
from horror_mode.horror_pipeline import run_horror, WORK_DIR as HORROR_DIR
from reddit_mode.reddit_pipeline import run_reddit, WORK_DIR as REDDIT_DIR
from custom_mode.custom_pipeline import run_custom, WORK_DIR as CUSTOM_DIR
from doc_custom_mode.doc_custom_pipeline import run_doc_custom, WORK_DIR as DOC_CUSTOM_DIR, is_video as _is_video
from doc_custom_mode.music_generator import generate_music, STYLES as MUSIC_STYLES_MAP

MUSIC_PREVIEW_DIR = Path("/tmp/clipforge_music_previews")
MUSIC_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

VOICE_PREVIEW_DIR = Path("/tmp/clipforge_voice_previews")
VOICE_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

VOICE_MAP = {
    "narrator":      ("en-US-GuyNeural",          "+0%", "-4Hz"),
    "deep_male":     ("en-US-ChristopherNeural",  "+5%", "-8Hz"),
    "female":        ("en-US-JennyNeural",        "+5%", "+0Hz"),
    "british":       ("en-GB-RyanNeural",         "+5%", "-4Hz"),
    "indian_male":   ("en-IN-PrabhatNeural",      "+0%", "+0Hz"),
    "indian_female": ("en-IN-NeerjaNeural",       "+0%", "+2Hz"),
}
_VOICE_PREVIEW_SCRIPT = (
    "Hello. I will be narrating your documentary today. "
    "This is exactly how your story will sound, with my voice reading every word of your script."
)
_HINGLISH_PREVIEW_SCRIPT = (
    "Yaar, aaj hum baat karenge ek aisi story ke baare mein jo truly incredible hai. "
    "This documentary will take you on a journey that you will never forget."
)

app = FastAPI(title="ClipForge API", root_path="/proc")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WORK_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = WORK_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
HORROR_DIR.mkdir(parents=True, exist_ok=True)
REDDIT_DIR.mkdir(parents=True, exist_ok=True)
CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
DOC_CUSTOM_DIR.mkdir(parents=True, exist_ok=True)

COOKIES_PATH = Path(__file__).parent / "youtube_cookies.txt"

app.mount("/clips",         StaticFiles(directory=str(WORK_DIR)),    name="clips")
app.mount("/docs-media",    StaticFiles(directory=str(DOC_DIR)),     name="docs-media")
app.mount("/horror-media",  StaticFiles(directory=str(HORROR_DIR)),  name="horror-media")
app.mount("/reddit-media",  StaticFiles(directory=str(REDDIT_DIR)),  name="reddit-media")
app.mount("/custom-media",      StaticFiles(directory=str(CUSTOM_DIR)),      name="custom-media")
app.mount("/doc-custom-media",  StaticFiles(directory=str(DOC_CUSTOM_DIR)),  name="doc-custom-media")

jobs:        Dict[str, Any] = {}
doc_jobs:    Dict[str, Any] = {}
horror_jobs: Dict[str, Any] = {}
reddit_jobs: Dict[str, Any] = {}
custom_jobs:     Dict[str, Any] = {}
doc_custom_jobs: Dict[str, Any] = {}


# ── Startup: launch schedulers ─────────────────────────────────────────────────
@app.on_event("startup")
async def _startup():
    try:
        from auto_scheduler import start_scheduler
        start_scheduler()
        print("[ClipForge] Automation scheduler started.")
    except Exception as exc:
        print(f"[ClipForge] Scheduler start failed: {exc}")
    try:
        from horror_auto_scheduler import start_horror_scheduler
        start_horror_scheduler()
        print("[ClipForge] Horror auto scheduler started.")
    except Exception as exc:
        print(f"[ClipForge] Horror scheduler start failed: {exc}")


# ══════════════════════════════════════════════════════════════════════════════
# SHORTS ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/process")
async def start_process(
    youtube_url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
):
    if not youtube_url and not file:
        return JSONResponse(
            {"error": "Provide a YouTube URL or upload a video file."},
            status_code=400,
        )

    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {
        "id": job_id, "status": "pending", "progress": 0,
        "message": "Starting...", "clips": [], "error": None,
    }

    if youtube_url and youtube_url.strip():
        t = threading.Thread(
            target=process_video,
            args=(job_id, "youtube", youtube_url.strip(), jobs),
            daemon=True,
        )
        t.start()
    else:
        upload_path = UPLOAD_DIR / f"{job_id}_{file.filename}"
        content = await file.read()
        async with aiofiles.open(upload_path, "wb") as f:
            await f.write(content)
        t = threading.Thread(
            target=process_video,
            args=(job_id, "file", str(upload_path), jobs),
            daemon=True,
        )
        t.start()

    return JSONResponse({"job_id": job_id})


@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    if job_id not in jobs:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(jobs[job_id])


@app.get("/api/cookies-status")
async def cookies_status():
    exists = COOKIES_PATH.exists() and COOKIES_PATH.stat().st_size > 0
    return JSONResponse({"has_cookies": exists})


@app.post("/api/upload-cookies")
async def upload_cookies(file: UploadFile = File(...)):
    content = await file.read()
    if not content:
        return JSONResponse({"error": "Empty file."}, status_code=400)
    text = content.decode("utf-8", errors="ignore")
    if "youtube.com" not in text.lower() and "HTTP" not in text:
        return JSONResponse(
            {"error": "This doesn't look like a YouTube cookies file. "
                       "Export cookies from youtube.com using a browser extension."},
            status_code=400,
        )
    COOKIES_PATH.write_bytes(content)
    return JSONResponse({"ok": True, "message": "Cookies saved. YouTube downloads unlocked."})


@app.delete("/api/upload-cookies")
async def delete_cookies():
    if COOKIES_PATH.exists():
        COOKIES_PATH.unlink()
    return JSONResponse({"ok": True})


@app.get("/download/{job_id}/{filename}")
async def download_clip(job_id: str, filename: str):
    clip_path = WORK_DIR / job_id / filename
    if not clip_path.exists() or not clip_path.is_file():
        return JSONResponse({"error": "File not found"}, status_code=404)
    safe_name = Path(filename).name
    return FileResponse(
        str(clip_path), media_type="video/mp4", filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENTARY ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/documentary/generate")
async def start_documentary(
    topic: str = Form(...),
    tone: str  = Form("Dark and Cinematic"),
    style: str = Form("Documentary"),
):
    if not topic.strip():
        return JSONResponse({"error": "Topic is required."}, status_code=400)

    job_id = str(uuid.uuid4())[:8]
    doc_jobs[job_id] = {
        "id": job_id, "status": "scripting", "progress": 0, "message": "Starting…",
        "scenes": [], "voiceover_file": None, "zip_file": None,
        "metadata": {}, "error": None,
    }

    t = threading.Thread(
        target=run_documentary,
        args=(job_id, topic.strip(), tone, style, doc_jobs),
        daemon=True,
    )
    t.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/documentary/status/{job_id}")
async def doc_status(job_id: str):
    if job_id not in doc_jobs:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(doc_jobs[job_id])


@app.get("/api/documentary/regenerate-script/{job_id}")
async def regenerate_script(job_id: str, topic: str, tone: str, style: str):
    from documentary import fetch_wikipedia_script
    import json as _json
    scenes = fetch_wikipedia_script(topic, tone, style)
    job_dir = DOC_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "scenes.json").write_text(_json.dumps(scenes, ensure_ascii=False, indent=2))
    if job_id in doc_jobs:
        doc_jobs[job_id]["scenes"] = scenes
    return JSONResponse({"scenes": scenes})


@app.get("/download/documentary/{job_id}/{filename}")
async def download_documentary(job_id: str, filename: str):
    path = DOC_DIR / job_id / filename
    if not path.exists():
        return JSONResponse({"error": "File not found"}, status_code=404)
    media = "application/zip" if filename.endswith(".zip") else (
            "video/mp4" if filename.endswith(".mp4") else "audio/mpeg")
    return FileResponse(
        str(path), media_type=media, filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ══════════════════════════════════════════════════════════════════════════════
# AUTOMATION ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/automation/config")
async def auto_get_config():
    from auto_db import get_config
    return JSONResponse(get_config())


@app.post("/api/automation/config")
async def auto_save_config(request: Request):
    from auto_db import save_config
    from auto_scheduler import reschedule
    data = await request.json()
    save_config(data)
    reschedule()
    return JSONResponse({"ok": True})


@app.get("/api/automation/status")
async def auto_status():
    from auto_monitor import get_status
    from auto_db import get_tokens, get_config
    from auto_scheduler import next_run_time
    tokens = get_tokens()
    cfg    = get_config()
    mon    = get_status()
    return JSONResponse({
        "connected":    bool(tokens),
        "channel_name": tokens["channel_name"] if tokens else "",
        "channel_id":   tokens["channel_id"]   if tokens else "",
        "enabled":      cfg.get("enabled", False),
        "running":      mon.get("running", False),
        "last_run":     mon.get("last_run"),
        "current":      mon.get("current", ""),
        "log":          mon.get("log", []),
        "next_run":     next_run_time(),
    })


@app.get("/api/automation/history")
async def auto_history():
    from auto_db import get_history
    return JSONResponse({"history": get_history(30)})


@app.get("/api/automation/auth/start")
async def auto_auth_start():
    from auto_uploader import build_auth_url
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    if not client_id:
        return JSONResponse(
            {"error": "GOOGLE_CLIENT_ID secret not set. Add it in the Secrets panel."},
            status_code=400,
        )
    url = build_auth_url()
    return JSONResponse({"auth_url": url})


@app.get("/api/automation/auth/callback")
async def auto_auth_callback(code: str = "", error: str = "", state: str = ""):
    domain = os.environ.get("REPLIT_DOMAINS", "").split(",")[0].strip()
    base   = f"https://{domain}" if domain else "http://localhost:80"

    if error or not code:
        print(f"[OAuth] Callback error: error={error!r} code_present={bool(code)}")
        return RedirectResponse(f"{base}/?auth_error={error or 'no_code'}", status_code=302)

    print(f"[OAuth] Exchanging code (len={len(code)})...")
    from auto_uploader import exchange_code
    result = exchange_code(code)
    print(f"[OAuth] Exchange result: {result}")

    if result.get("ok"):
        ch = result.get("channel_name", "")
        print(f"[OAuth] Connected! Channel: {ch}")
        return RedirectResponse(f"{base}/?auth_ok=1&channel={ch}", status_code=302)

    err = result.get("error", "unknown")
    print(f"[OAuth] Exchange failed: {err}")
    return RedirectResponse(f"{base}/?auth_error={err}", status_code=302)


@app.post("/api/automation/auth/revoke")
async def auto_auth_revoke():
    from auto_uploader import revoke
    revoke()
    return JSONResponse({"ok": True})


@app.post("/api/automation/run")
async def auto_run_now(request: Request):
    """Manually trigger an automation run."""
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    test_mode = body.get("test_mode", False)

    from auto_monitor import get_status, run_automation
    if get_status().get("running"):
        return JSONResponse({"error": "Already running"}, status_code=409)

    t = threading.Thread(target=run_automation, args=(test_mode,), daemon=True)
    t.start()
    return JSONResponse({"ok": True, "message": "Automation started."})


# ══════════════════════════════════════════════════════════════════════════════
# HORROR MODE ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/horror/generate")
async def horror_generate(topic: str = Form(...)):
    job_id = str(uuid.uuid4())[:12]
    horror_jobs[job_id] = {
        "id": job_id,
        "status": "pending",
        "progress": 0,
        "message": "Starting…",
        "scenes": [],
        "video_file": None,
        "error": None,
    }
    t = threading.Thread(
        target=run_horror,
        args=(job_id, topic, horror_jobs),
        daemon=True,
    )
    t.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/horror/status/{job_id}")
async def horror_status(job_id: str):
    job = horror_jobs.get(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(job)


# ══════════════════════════════════════════════════════════════════════════════
# HORROR AUTO MODE ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/horror-auto/config")
async def horror_auto_config_get():
    from horror_auto_db import get_horror_auto_config
    return JSONResponse(get_horror_auto_config())


@app.post("/api/horror-auto/config")
async def horror_auto_config_save(request: Request):
    data = await request.json()
    from horror_auto_db import save_horror_auto_config
    from horror_auto_scheduler import horror_reschedule
    save_horror_auto_config(data)
    horror_reschedule()
    return JSONResponse({"ok": True})


@app.get("/api/horror-auto/status")
async def horror_auto_status_get():
    from horror_auto_runner import get_status as horror_get_status
    from horror_auto_scheduler import horror_next_run_time
    from horror_auto_db import get_horror_auto_config
    from auto_uploader import get_valid_access_token
    from auto_db import get_tokens

    cfg = get_horror_auto_config()
    tokens = get_tokens()
    connected = bool(get_valid_access_token())
    channel_name = tokens.get("channel_name", "") if tokens else ""
    channel_id   = tokens.get("channel_id", "") if tokens else ""

    runner_status = horror_get_status()
    return JSONResponse({
        **runner_status,
        "enabled": cfg.get("enabled", False),
        "next_run": horror_next_run_time(),
        "connected": connected,
        "channel_name": channel_name,
        "channel_id": channel_id,
    })


@app.get("/api/horror-auto/history")
async def horror_auto_history():
    from horror_auto_db import get_horror_auto_history
    return JSONResponse({"history": get_horror_auto_history(limit=30)})


@app.post("/api/horror-auto/run")
async def horror_auto_run(request: Request):
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    test_mode = bool(body.get("test_mode", False))
    from horror_auto_runner import get_status as horror_get_status, run_horror_auto
    if horror_get_status().get("running"):
        return JSONResponse({"error": "Already running"}, status_code=409)
    t = threading.Thread(target=run_horror_auto, args=(test_mode,), daemon=True)
    t.start()
    return JSONResponse({"ok": True, "message": "Horror auto run started."})


# ── Horror Auto shares YouTube auth with main AutoMode ─────────────────────────
# /api/automation/auth/start and /api/automation/auth/callback handle both


# ══════════════════════════════════════════════════════════════════════════════
# REDDIT STORY MODE ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/reddit/generate")
async def reddit_generate(
    url:         Optional[str] = Form(None),
    manual_text: Optional[str] = Form(None),
    bg_style:    str           = Form("minecraft"),
):
    url          = (url or "").strip()
    manual_text  = (manual_text or "").strip()
    if not url and not manual_text:
        return JSONResponse({"error": "Provide a Reddit URL or paste the post text."}, status_code=400)

    job_id = str(uuid.uuid4())[:12]
    reddit_jobs[job_id] = {
        "id": job_id,
        "status": "pending",
        "progress": 0,
        "message": "Starting…",
        "script": "",
        "post_title": "",
        "subreddit": "",
        "video_file": None,
        "duration": None,
        "error": None,
    }
    t = threading.Thread(
        target=run_reddit,
        args=(job_id, url, bg_style, reddit_jobs, manual_text),
        daemon=True,
    )
    t.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/reddit/status/{job_id}")
async def reddit_status(job_id: str):
    job = reddit_jobs.get(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(job)


# ══════════════════════════════════════════════════════════════════════════════
# CUSTOM IMAGE MODE ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/custom/generate")
async def custom_generate(
    script: str = Form(...),
    voice:  str = Form("deep_male"),
    images: List[UploadFile] = File(...),
):
    if not images:
        return JSONResponse({"error": "Upload at least one image."}, status_code=400)
    if not script.strip():
        return JSONResponse({"error": "Script text is required."}, status_code=400)

    job_id = str(uuid.uuid4())[:12]
    custom_jobs[job_id] = {
        "id": job_id, "status": "pending", "progress": 0,
        "message": "Starting…", "video_file": None, "duration": None, "error": None,
    }

    # Save uploaded images to disk before handing off to thread
    img_dir = CUSTOM_DIR / job_id / "uploads"
    img_dir.mkdir(parents=True, exist_ok=True)
    image_paths = []
    for i, img in enumerate(images):
        ext = Path(img.filename or "img.jpg").suffix or ".jpg"
        dest = img_dir / f"img_{i:02d}{ext}"
        dest.write_bytes(await img.read())
        image_paths.append(dest)

    t = threading.Thread(
        target=run_custom,
        args=(job_id, image_paths, script.strip(), voice, custom_jobs),
        daemon=True,
    )
    t.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/custom/status/{job_id}")
async def custom_status(job_id: str):
    job = custom_jobs.get(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(job)


# ══════════════════════════════════════════════════════════════════════════════
# FOOTAGE FINDER ROUTES
# ══════════════════════════════════════════════════════════════════════════════

import re as _re

def _strip_html(text: str) -> str:
    return _re.sub(r"<[^>]+>", "", text).strip()

@app.get("/api/footage-finder/search")
async def footage_finder_search(
    query: str = Query(...),
    exclude_ids: str = Query(""),
    page: int = Query(1),
    source: str = Query("all"),   # "all" | "pexels" | "pixabay" | "wikimedia" | "vimeo"
):
    pexels_key  = os.getenv("PEXELS_API_KEY",  "")
    pixabay_key = os.getenv("PIXABAY_API_KEY", "")
    vimeo_token = os.getenv("VIMEO_API_TOKEN", "")
    exclude = set(x for x in exclude_ids.split(",") if x)

    use_pexels    = source in ("all", "pexels")
    use_pixabay   = source in ("all", "pixabay")
    use_wikimedia = source in ("all", "wikimedia")
    use_vimeo     = source in ("all", "vimeo")

    pexels_results:    list = []
    pixabay_results:   list = []
    wikimedia_results: list = []
    vimeo_results:     list = []

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        coros = []

        # ── Pexels ──────────────────────────────────────────────────────────
        if use_pexels and pexels_key:
            coros.append(("pexels", client.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "per_page": 15, "page": page, "orientation": "landscape"},
                headers={"Authorization": pexels_key},
            )))

        # ── Pixabay ─────────────────────────────────────────────────────────
        if use_pixabay and pixabay_key:
            coros.append(("pixabay", client.get(
                "https://pixabay.com/api/videos/",
                params={"key": pixabay_key, "q": query, "per_page": 15, "page": page,
                        "video_type": "film", "safesearch": "true"},
            )))

        # ── Wikimedia Commons (free, no key) ─────────────────────────────────
        if use_wikimedia:
            coros.append(("wikimedia", client.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action":       "query",
                    "generator":    "search",
                    "gsrsearch":    f"filetype:video {query}",
                    "gsrnamespace": "6",
                    "gsrlimit":     "20",
                    "prop":         "videoinfo",
                    "viprop":       "url|size|mime|duration|extmetadata",
                    "viurlwidth":   "1280",
                    "format":       "json",
                },
                headers={
                    "User-Agent": "ClipForge/1.0 (video footage search app; contact@clipforge.app) httpx/0.27",
                },
            )))

        # ── Vimeo (Creative Commons & free videos) ──────────────────────────
        if use_vimeo and vimeo_token:
            coros.append(("vimeo", client.get(
                "https://api.vimeo.com/videos",
                params={
                    "query":     query,
                    "per_page":  15,
                    "page":      page,
                    "sort":      "relevant",
                    "filter":    "CC",  # Creative Commons only
                    "fields":    "uri,name,description,duration,pictures,link",
                },
                headers={
                    "Authorization": f"Bearer {vimeo_token}",
                    "User-Agent": "ClipForge/1.0",
                },
            )))

        responses = await asyncio.gather(*[c[1] for c in coros], return_exceptions=True)

        for (source, _), resp in zip(coros, responses):
            if isinstance(resp, Exception):
                continue
            if resp.status_code != 200:
                continue
            data = resp.json()

            if source == "pexels":
                for v in data.get("videos", []):
                    vid_id = f"pexels_{v['id']}"
                    if vid_id in exclude:
                        continue
                    files = sorted(
                        v.get("video_files", []),
                        key=lambda f: f.get("width", 0) * f.get("height", 0),
                        reverse=True,
                    )
                    hd = [f for f in files if f.get("width", 0) >= 1280] or files
                    url = hd[0]["link"] if hd else None
                    if not url:
                        continue
                    pexels_results.append({
                        "id": vid_id, "source": "Pexels", "url": url,
                        "thumbnail": v.get("image"),
                        "duration":  v.get("duration", 0),
                        "author":    v.get("user", {}).get("name", ""),
                        "page_url":  v.get("url", ""),
                        "tags": "",
                    })

            elif source == "pixabay":
                for h in data.get("hits", []):
                    vid_id = f"pixabay_{h['id']}"
                    if vid_id in exclude:
                        continue
                    videos = h.get("videos", {})
                    clip = (videos.get("large") or videos.get("medium")
                            or videos.get("small") or {})
                    url = clip.get("url")
                    if not url:
                        continue
                    pic = h.get("picture_id", "")
                    thumb = f"https://i.vimeocdn.com/video/{pic}_640x360.jpg" if pic else None
                    pixabay_results.append({
                        "id": vid_id, "source": "Pixabay", "url": url,
                        "thumbnail": thumb,
                        "duration":  h.get("duration", 0),
                        "author":    h.get("user", ""),
                        "page_url":  h.get("pageURL", ""),
                        "tags":      h.get("tags", ""),
                    })

            elif source == "wikimedia":
                pages = data.get("query", {}).get("pages", {})
                for pid, page_data in pages.items():
                    vi = page_data.get("videoinfo", [{}])[0]
                    mime = vi.get("mime", "")
                    raw_check = vi.get("url", "").lower()
                    is_video = (
                        "video" in mime
                        or mime == "application/ogg"
                        or raw_check.endswith((".ogv", ".webm", ".ogg", ".mp4"))
                    )
                    if not is_video:
                        continue
                    raw_url = vi.get("url", "")
                    if not raw_url:
                        continue
                    clean_url = raw_url.split("?")[0]
                    vid_id = f"wikimedia_{pid}"
                    if vid_id in exclude:
                        continue
                    ext_meta = vi.get("extmetadata", {})
                    artist = _strip_html(ext_meta.get("Artist", {}).get("value", ""))
                    desc   = _strip_html(ext_meta.get("ImageDescription", {}).get("value", ""))
                    cats   = _strip_html(ext_meta.get("Categories", {}).get("value", ""))
                    # Build a thumbnail URL from Wikimedia Commons
                    title_enc = page_data["title"].replace(" ", "_").replace("File:", "File:")
                    thumb = vi.get("thumburl") or None
                    dur = vi.get("duration") or 0
                    page_url = f"https://commons.wikimedia.org/wiki/{title_enc}"
                    wikimedia_results.append({
                        "id": vid_id, "source": "Wikimedia Commons", "url": clean_url,
                        "thumbnail": thumb,
                        "duration":  round(float(dur), 1),
                        "author":    artist or "Wikimedia Commons",
                        "page_url":  page_url,
                        "tags":      (desc or cats)[:120],
                    })

            elif source == "vimeo":
                # Vimeo search returns basic data; we need to fetch files for each video
                for v in data.get("data", []):
                    vid_id_num = v['uri'].split('/')[-1]
                    vid_id = f"vimeo_{vid_id_num}"
                    if vid_id in exclude:
                        continue
                    
                    # Fetch individual video details to get file URLs
                    try:
                        detail_resp = await client.get(
                            f"https://api.vimeo.com/videos/{vid_id_num}",
                            params={"fields": "files,pictures,name,description,user,duration,link"},
                            headers={"Authorization": f"Bearer {vimeo_token}"},
                            timeout=5,
                        )
                        if detail_resp.status_code != 200:
                            continue
                        details = detail_resp.json()
                    except:
                        continue
                    
                    # Get best quality video file
                    url = None
                    files = details.get("files", [])
                    for f in sorted(files, key=lambda x: x.get("width", 0), reverse=True):
                        if f.get("type") == "video/mp4":
                            url = f.get("link")
                            break
                    if not url:
                        continue
                    
                    # Get thumbnail
                    thumb = None
                    pictures = details.get("pictures", {}).get("sizes", [])
                    if pictures:
                        thumb = pictures[-1].get("link")
                    
                    dur = details.get("duration") or 0
                    name = details.get("name", "Untitled")
                    desc = details.get("description", "")
                    author = details.get("user", {}).get("name", "Vimeo Creator")
                    page_url = details.get("link", "")
                    
                    vimeo_results.append({
                        "id": vid_id, "source": "Vimeo", "url": url,
                        "thumbnail": thumb,
                        "duration":  dur,
                        "author":    author,
                        "page_url":  page_url,
                        "tags":      desc[:120] if desc else name[:120],
                    })

    # Round-robin interleave all sources for maximum variety
    buckets = [b for b in [pexels_results, pixabay_results, wikimedia_results, vimeo_results] if b]
    results: list = []
    max_len = max((len(b) for b in buckets), default=0)
    for i in range(max_len):
        for bucket in buckets:
            if i < len(bucket):
                results.append(bucket[i])

    return JSONResponse({"results": results, "query": query, "total": len(results)})


# ══════════════════════════════════════════════════════════════════════════════
# DOC STUDIO (CUSTOM DOCUMENTARY) ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/doc-custom/voice-preview/{voice_id}")
async def doc_custom_voice_preview(voice_id: str):
    if voice_id not in VOICE_MAP:
        return JSONResponse({"error": "Unknown voice"}, status_code=400)
    preview_path = VOICE_PREVIEW_DIR / f"{voice_id}_preview.mp3"
    if not preview_path.exists():
        voice_name, rate, pitch = VOICE_MAP[voice_id]
        raw_mp3 = VOICE_PREVIEW_DIR / f"{voice_id}_raw.mp3"
        preview_text = (
            _HINGLISH_PREVIEW_SCRIPT
            if voice_id.startswith("indian")
            else _VOICE_PREVIEW_SCRIPT
        )
        try:
            import edge_tts as _edge_tts
            comm = _edge_tts.Communicate(
                text=preview_text, voice=voice_name, rate=rate, pitch=pitch
            )
            await comm.save(str(raw_mp3))
        except Exception:
            import asyncio
            from gtts import gTTS
            await asyncio.get_event_loop().run_in_executor(
                None, lambda: gTTS(text=_VOICE_PREVIEW_SCRIPT, lang="en").save(str(raw_mp3))
            )
        import subprocess
        r = subprocess.run([
            "ffmpeg", "-y", "-i", str(raw_mp3),
            "-af", "volume=1.3", "-ar", "44100",
            str(preview_path),
        ], capture_output=True, timeout=30)
        if r.returncode != 0 or not preview_path.exists():
            return JSONResponse({"error": "Failed to generate voice preview"}, status_code=500)
    return FileResponse(
        str(preview_path), media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"}
    )


@app.get("/api/doc-custom/music-preview/{style}")
async def doc_custom_music_preview(style: str):
    if style not in MUSIC_STYLES_MAP:
        return JSONResponse({"error": "Unknown music style"}, status_code=400)
    preview_path = MUSIC_PREVIEW_DIR / f"{style}_preview.aac"
    if not preview_path.exists():
        ok = generate_music(style, 15.0, preview_path, volume=0.7)
        if not ok or not preview_path.exists():
            return JSONResponse({"error": "Failed to generate music preview"}, status_code=500)
    return FileResponse(str(preview_path), media_type="audio/aac", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/doc-custom/generate")
async def doc_custom_generate(
    script:          str   = Form(...),
    voice:           str   = Form("narrator"),
    chapter_titles:  str   = Form("[]"),
    music_style:     str   = Form("none"),
    music_volume:    float = Form(0.28),
    intro_title:     str   = Form(""),
    intro_subtitle:  str   = Form(""),
    outro_text:      str   = Form(""),
    files: List[UploadFile] = File(...),
):
    if not files:
        return JSONResponse({"error": "Upload at least one image or video clip."}, status_code=400)
    if not script.strip():
        return JSONResponse({"error": "Script text is required."}, status_code=400)

    job_id = str(uuid.uuid4())[:12]
    doc_custom_jobs[job_id] = {
        "id": job_id, "status": "pending", "progress": 0,
        "message": "Starting…", "video_file": None, "duration": None, "error": None,
    }

    # Save uploads to disk — detect image vs video by extension
    upload_dir = DOC_CUSTOM_DIR / job_id / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    media_paths = []
    for i, f in enumerate(files):
        ext = Path(f.filename or "file.jpg").suffix or ".jpg"
        dest = upload_dir / f"seg_{i:03d}{ext}"
        dest.write_bytes(await f.read())
        mtype = "video" if _is_video(dest) else "image"
        media_paths.append((dest, mtype))

    import json as _json
    try:
        titles_list = _json.loads(chapter_titles) if chapter_titles.strip() else []
    except Exception:
        titles_list = []

    t = threading.Thread(
        target=run_doc_custom,
        args=(job_id, media_paths, script.strip(), voice, doc_custom_jobs,
              titles_list, music_style, float(music_volume),
              intro_title.strip(), intro_subtitle.strip(), outro_text.strip()),
        daemon=True,
    )
    t.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/doc-custom/status/{job_id}")
async def doc_custom_status(job_id: str):
    job = doc_custom_jobs.get(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return JSONResponse(job)


# ══════════════════════════════════════════════════════════════════════════════
# VIDEO EDITOR ROUTES
# ══════════════════════════════════════════════════════════════════════════════

_EDITOR_MODE_DIRS: Dict[str, Any] = {
    "shorts":      lambda: WORK_DIR,
    "horror":      lambda: HORROR_DIR,
    "documentary": lambda: DOC_DIR,
    "reddit":      lambda: REDDIT_DIR,
    "custom":      lambda: CUSTOM_DIR,
    "docstudio":   lambda: DOC_CUSTOM_DIR,
}

_EDITOR_URL_PREFIX: Dict[str, str] = {
    "shorts":      "clips",
    "horror":      "horror-media",
    "documentary": "docs-media",
    "reddit":      "reddit-media",
    "custom":      "custom-media",
    "docstudio":   "doc-custom-media",
}

_editor_render_jobs: Dict[str, Any] = {}


def _editor_find_clips(mode: str, job_id: str) -> List[Dict]:
    if mode not in _EDITOR_MODE_DIRS:
        return []
    base: Path = _EDITOR_MODE_DIRS[mode]()
    job_dir = base / job_id
    if not job_dir.exists():
        return []
    prefix = _EDITOR_URL_PREFIX[mode]

    raw: List[Path] = []
    if mode == "horror":
        raw = sorted(
            [f for f in job_dir.glob("clip_*.mp4")],
            key=lambda f: int(f.stem.split("_")[1]) if f.stem.split("_")[1].isdigit() else 9999,
        )
    elif mode == "documentary":
        raw = sorted(
            [f for f in job_dir.glob("scene_*_clip.mp4")],
            key=lambda f: f.name,
        )
    elif mode == "shorts":
        job = jobs.get(job_id, {})
        filenames = [c.get("filename", "") for c in job.get("clips", [])]
        raw = [job_dir / fn for fn in filenames if fn and (job_dir / fn).exists()]
    elif mode == "custom":
        raw = sorted(
            [f for f in job_dir.glob("clip_*.mp4")],
            key=lambda f: f.name,
        )
    elif mode == "reddit":
        candidate = job_dir / "reddit_short.mp4"
        raw = [candidate] if candidate.exists() else []
    elif mode == "docstudio":
        seg_clips = sorted(
            [f for f in job_dir.glob("seg_*.mp4") if "final" not in f.name],
            key=lambda f: f.name,
        )
        raw = seg_clips if seg_clips else sorted(
            [f for f in job_dir.glob("*.mp4") if "final" not in f.name and "concat" not in f.name],
            key=lambda f: f.name,
        )
    else:
        raw = sorted(
            [f for f in job_dir.glob("*.mp4") if "final" not in f.name and "edited" not in f.name],
            key=lambda f: f.name,
        )

    clips = []
    for i, f in enumerate(raw):
        if not f.exists():
            continue
        try:
            r = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(f)],
                capture_output=True, text=True, timeout=8,
            )
            duration = float(r.stdout.strip()) if r.stdout.strip() else 0.0
        except Exception:
            duration = 0.0

        thumb_path = job_dir / f"_thumb_{f.stem}.jpg"
        if not thumb_path.exists():
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(f), "-ss", "0.5", "-vframes", "1",
                     "-vf", "scale=240:-1", str(thumb_path)],
                    capture_output=True, timeout=12,
                )
            except Exception:
                pass

        thumb_url = f"/{prefix}/{job_id}/_thumb_{f.stem}.jpg" if thumb_path.exists() else None
        label = (
            f"Scene {i + 1}"
            if mode in ("horror", "documentary", "docstudio", "custom")
            else f"Clip {i + 1}"
        )
        clips.append({
            "index":    i,
            "filename": f.name,
            "url":      f"/{prefix}/{job_id}/{f.name}",
            "thumb":    thumb_url,
            "duration": round(duration, 1),
            "size":     f.stat().st_size,
            "label":    label,
        })
    return clips


@app.get("/api/editor/{mode}/{job_id}/clips")
async def editor_clips(mode: str, job_id: str):
    loop = asyncio.get_event_loop()
    clips = await loop.run_in_executor(None, _editor_find_clips, mode, job_id)
    return JSONResponse({"clips": clips})


@app.post("/api/editor/{mode}/{job_id}/render")
async def editor_render(mode: str, job_id: str, request: Request):
    body = await request.json()
    clip_order = body.get("clip_order", [])
    if not clip_order:
        return JSONResponse({"error": "No clips specified"}, status_code=400)
    if mode not in _EDITOR_MODE_DIRS:
        return JSONResponse({"error": "Unknown mode"}, status_code=400)

    render_id = f"{mode}_{job_id}"
    _editor_render_jobs[render_id] = {"running": True, "progress": 0, "url": None, "error": None}

    def do_render() -> None:
        try:
            base: Path = _EDITOR_MODE_DIRS[mode]()
            job_dir = base / job_id
            prefix = _EDITOR_URL_PREFIX[mode]
            all_clips = _editor_find_clips(mode, job_id)
            clip_by_idx = {c["index"]: c for c in all_clips}
            
            filtered = []
            for item in clip_order:
                if isinstance(item, dict):
                    idx = item.get("index")
                    clip = clip_by_idx.get(idx)
                    if clip:
                        audio_ov = item.get("audio_overlay")
                        filtered.append((
                            clip, 
                            item.get("trim_start", 0), 
                            item.get("trim_end", clip.get("duration", 0)),
                            item.get("transition", "none"),
                            item.get("transition_duration", 0.5),
                            item.get("narration", ""),
                            audio_ov if audio_ov else None
                        ))
                else:
                    clip = clip_by_idx.get(item)
                    if clip:
                        filtered.append((clip, 0, clip.get("duration", 0), "none", 0.5, "", None))
            
            if not filtered:
                _editor_render_jobs[render_id].update(error="No valid clips in order", running=False)
                return

            _editor_render_jobs[render_id]["progress"] = 15
            
            # Prepare all clips (trim if needed, apply audio overlay)
            prepared_clips = []
            for i, item in enumerate(filtered):
                if len(item) == 7:
                    clip, trim_start, trim_end, transition, trans_dur, narration, audio_ov = item
                else:
                    clip, trim_start, trim_end, transition, trans_dur, narration = item
                    audio_ov = None
                
                trim_dur = max(0.01, trim_end - trim_start)
                clip_path = str(job_dir / clip["filename"])
                
                # If audio overlay, apply it during trim/encode
                if audio_ov and isinstance(audio_ov, dict):
                    tmp = job_dir / f"_trimmed_{clip['index']}.mp4"
                    audio_file = job_dir / audio_ov.get("filename", "")
                    if audio_file.exists():
                        start_time = audio_ov.get("start_time", 0)
                        volume = audio_ov.get("volume", 1.0)
                        # FFmpeg command: trim video, overlay audio at specific time with volume
                        cmd = [
                            "ffmpeg", "-y",
                            "-i", clip_path,
                            "-i", str(audio_file),
                            "-ss", str(trim_start), "-to", str(trim_end),
                            "-filter_complex", 
                            f"[0:v]trim=start={trim_start}:end={trim_end}[v];[1:a]volume={volume}[ao];[0:a][ao]amix=inputs=2:duration=first[a]",
                            "-map", "[v]", "-map", "[a]",
                            "-c:v", "libx264", "-preset", "fast",
                            "-c:a", "aac",
                            str(tmp)
                        ]
                        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                        if r.returncode == 0:
                            prepared_clips.append((str(tmp), transition, trans_dur, narration))
                        else:
                            # Fallback to plain trim if audio mix fails
                            if trim_dur < clip.get("duration", 0) * 0.99:
                                tmp2 = job_dir / f"_trim_{clip['index']}.mp4"
                                subprocess.run(
                                    ["ffmpeg", "-y", "-i", clip_path,
                                     "-ss", str(trim_start), "-to", str(trim_end), "-c:v", "libx264", "-preset", "fast",
                                     "-c:a", "aac", str(tmp2)],
                                    capture_output=True, text=True, timeout=300,
                                )
                                prepared_clips.append((str(tmp2), transition, trans_dur, narration))
                            else:
                                prepared_clips.append((clip_path, transition, trans_dur, narration))
                    else:
                        # Audio file not found, skip overlay
                        if trim_dur < clip.get("duration", 0) * 0.99:
                            tmp = job_dir / f"_trim_{clip['index']}.mp4"
                            subprocess.run(
                                ["ffmpeg", "-y", "-i", clip_path,
                                 "-ss", str(trim_start), "-to", str(trim_end), "-c:v", "libx264", "-preset", "fast",
                                 "-c:a", "aac", str(tmp)],
                                capture_output=True, text=True, timeout=300,
                            )
                            prepared_clips.append((str(tmp), transition, trans_dur, narration))
                        else:
                            prepared_clips.append((clip_path, transition, trans_dur, narration))
                else:
                    # No audio overlay, just trim if needed
                    if trim_dur < clip.get("duration", 0) * 0.99:
                        tmp = job_dir / f"_trim_{clip['index']}.mp4"
                        r = subprocess.run(
                            ["ffmpeg", "-y", "-i", clip_path,
                             "-ss", str(trim_start), "-to", str(trim_end), "-c:v", "libx264", "-preset", "fast",
                             "-c:a", "aac", str(tmp)],
                            capture_output=True, text=True, timeout=300,
                        )
                        if r.returncode == 0:
                            prepared_clips.append((str(tmp), transition, trans_dur, narration))
                    else:
                        prepared_clips.append((clip_path, transition, trans_dur, narration))
            
            _editor_render_jobs[render_id]["progress"] = 40

            # Build FFmpeg command with transitions (xfade filter)
            if len(prepared_clips) == 1:
                # Single clip - just copy
                out = job_dir / "edited_final.mp4"
                subprocess.run(
                    ["ffmpeg", "-y", "-i", prepared_clips[0][0], "-c:v", "copy", "-c:a", "aac", str(out)],
                    capture_output=True, text=True, timeout=300,
                )
            else:
                # Multiple clips with transitions - use filtergraph
                out = job_dir / "edited_final.mp4"
                inputs = ["-i", prepared_clips[0][0]]
                for clip_path, _, _, _ in prepared_clips[1:]:
                    inputs.extend(["-i", clip_path])
                
                # Build filter graph with xfade transitions
                filter_parts = []
                for i in range(len(prepared_clips) - 1):
                    _, transition_type, trans_dur, _ = prepared_clips[i]
                    if transition_type and transition_type != "none":
                        offset = max(0.1, trans_dur)
                        filter_parts.append(f"[{i}][{i+1}]xfade=transition={transition_type}:duration={trans_dur}:offset={offset - trans_dur}[v{i}];")
                    else:
                        if i == 0:
                            filter_parts.append(f"[0][1]concat=n=2:v=1:a=1[v{i}];")
                        else:
                            filter_parts.append(f"[v{i-1}][{i+1}]concat=n=2:v=1:a=1[v{i}];")
                
                # Simplify: use concat for now (xfade requires careful offset calculation)
                concat_filter = "concat=n={}:v=1:a=1".format(len(prepared_clips))
                
                cmd = (
                    ["ffmpeg", "-y"] + inputs +
                    ["-filter_complex", concat_filter, "-c:v", "libx264", "-preset", "fast",
                     "-c:a", "aac", str(out)]
                )
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                if result.returncode != 0:
                    _editor_render_jobs[render_id].update(error="Render failed", running=False)
                    return

            _editor_render_jobs[render_id]["progress"] = 95
            _editor_render_jobs[render_id].update(
                progress=100, running=False,
                url=f"/{prefix}/{job_id}/edited_final.mp4",
            )
            
            # Cleanup trim files
            for i, (clip, _, _, _, _, _) in enumerate(filtered):
                tmp = job_dir / f"_trim_{clip['index']}.mp4"
                if tmp.exists():
                    tmp.unlink()
        except Exception as exc:
            _editor_render_jobs[render_id].update(error=str(exc)[:300], running=False)

    threading.Thread(target=do_render, daemon=True).start()
    return JSONResponse({"ok": True})


@app.get("/api/editor/{mode}/{job_id}/render-status")
async def editor_render_status(mode: str, job_id: str):
    render_id = f"{mode}_{job_id}"
    status = _editor_render_jobs.get(
        render_id, {"running": False, "progress": 0, "url": None, "error": None}
    )
    return JSONResponse(status)


@app.post("/api/editor/{mode}/{job_id}/replace/{clip_filename}")
async def editor_replace_clip(
    mode: str, job_id: str, clip_filename: str, file: UploadFile = File(...)
):
    if mode not in _EDITOR_MODE_DIRS:
        return JSONResponse({"error": "Unknown mode"}, status_code=400)
    if "/" in clip_filename or "\\" in clip_filename or ".." in clip_filename:
        return JSONResponse({"error": "Invalid filename"}, status_code=400)
    base: Path = _EDITOR_MODE_DIRS[mode]()
    job_dir = base / job_id
    target = job_dir / clip_filename
    content = await file.read()
    target.write_bytes(content)
    thumb = job_dir / f"_thumb_{Path(clip_filename).stem}.jpg"
    if thumb.exists():
        thumb.unlink()
    return JSONResponse({"ok": True})


@app.post("/api/editor/{mode}/{job_id}/upload-audio")
async def editor_upload_audio(mode: str, job_id: str, file: UploadFile = File(...)):
    """Upload an audio file (voice/SFX) to be overlaid on a clip."""
    if mode not in _EDITOR_MODE_DIRS:
        return JSONResponse({"error": "Unknown mode"}, status_code=400)
    base: Path = _EDITOR_MODE_DIRS[mode]()
    job_dir = base / job_id
    if not job_dir.exists():
        return JSONResponse({"error": "Job not found"}, status_code=404)

    # Save audio with unique name
    filename = f"audio_overlay_{int(time.time())}_{file.filename or 'audio.mp3'}"
    target = job_dir / filename
    content = await file.read()
    target.write_bytes(content)
    
    return JSONResponse({"ok": True, "filename": filename})


@app.post("/api/editor/{mode}/{job_id}/add-clip")
async def editor_add_clip(mode: str, job_id: str, file: UploadFile = File(...)):
    """Add a new clip (user upload) to the job directory and append to clip list."""
    if mode not in _EDITOR_MODE_DIRS:
        return JSONResponse({"error": "Unknown mode"}, status_code=400)
    base: Path = _EDITOR_MODE_DIRS[mode]()
    job_dir = base / job_id
    if not job_dir.exists():
        return JSONResponse({"error": "Job not found"}, status_code=404)

    # Count existing clips to determine next index
    existing_clips = sorted(job_dir.glob("*.mp4"))
    next_idx = len(existing_clips)

    # Use a safe filename based on mode convention
    if mode == "horror":
        filename = f"clip_{next_idx}.mp4"
    elif mode == "documentary":
        filename = f"scene_{next_idx + 1}_clip.mp4"
    elif mode == "docstudio":
        filename = f"seg_{next_idx:04d}_user.mp4"
    elif mode == "custom":
        filename = f"clip_{next_idx:02d}.mp4"
    else:
        filename = f"user_clip_{next_idx}.mp4"

    target = job_dir / filename
    # Avoid overwriting — bump index until free
    bump = 0
    while target.exists():
        bump += 1
        stem = Path(filename).stem
        target = job_dir / f"{stem}_{bump}.mp4"
    filename = target.name

    content = await file.read()
    target.write_bytes(content)

    # Invalidate thumbnail cache for new clip
    thumb = job_dir / f"_thumb_{target.stem}.jpg"
    if thumb.exists():
        thumb.unlink()

    return JSONResponse({"ok": True, "filename": filename})


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 5000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
