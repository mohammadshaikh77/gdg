import os
import uuid
import threading
from pathlib import Path
from typing import Dict, Any, Optional

import aiofiles
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from processor import process_video, WORK_DIR
from documentary import run_documentary, WORK_DIR as DOC_DIR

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

# Persistent cookies file — survives server restarts
COOKIES_PATH = Path(__file__).parent / "youtube_cookies.txt"

app.mount("/clips", StaticFiles(directory=str(WORK_DIR)), name="clips")
app.mount("/docs-media", StaticFiles(directory=str(DOC_DIR)), name="docs-media")

jobs: Dict[str, Any] = {}
doc_jobs: Dict[str, Any] = {}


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
        "id": job_id,
        "status": "pending",
        "progress": 0,
        "message": "Starting...",
        "clips": [],
        "error": None,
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
    # Basic sanity check — Netscape cookie files start with a comment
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
        str(clip_path),
        media_type="video/mp4",
        filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@app.post("/api/documentary/generate")
async def start_documentary(
    topic: str = Form(...),
    tone: str = Form("Dark and Cinematic"),
    style: str = Form("Documentary"),
):
    if not topic.strip():
        return JSONResponse({"error": "Topic is required."}, status_code=400)

    job_id = str(uuid.uuid4())[:8]
    doc_jobs[job_id] = {
        "id": job_id,
        "status": "scripting",
        "progress": 0,
        "message": "Starting…",
        "scenes": [],
        "voiceover_file": None,
        "zip_file": None,
        "metadata": {},
        "error": None,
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
    """Re-run only Step 1 (script) without re-fetching visuals."""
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
    if filename.endswith(".zip"):
        media = "application/zip"
    elif filename.endswith(".mp4"):
        media = "video/mp4"
    else:
        media = "audio/mpeg"
    return FileResponse(
        str(path), media_type=media, filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 5000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
