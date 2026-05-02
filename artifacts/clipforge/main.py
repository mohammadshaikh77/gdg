import os
import uuid
import threading
from pathlib import Path
from typing import Dict, Any, Optional

import aiofiles
from fastapi import FastAPI, UploadFile, File, Form, Request
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from processor import process_video, WORK_DIR

app = FastAPI(title="ClipForge")

WORK_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = WORK_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/clips", StaticFiles(directory=str(WORK_DIR)), name="clips")

BASE_DIR = Path(__file__).parent
INDEX_HTML = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")

jobs: Dict[str, Any] = {}


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(content=INDEX_HTML)


@app.post("/api/process")
async def start_process(
    youtube_url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
):
    if not youtube_url and not file:
        return JSONResponse({"error": "Provide a YouTube URL or upload a video file."}, status_code=400)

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


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 5000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
