import os
import re
import uuid
import json
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, Optional, List

import yt_dlp
from faster_whisper import WhisperModel

from clip_detector import detect_viral_moments

WORK_DIR = Path(__file__).parent / "output"

_whisper_model: Optional[WhisperModel] = None
_model_lock = threading.Lock()


def get_model() -> WhisperModel:
    global _whisper_model
    with _model_lock:
        if _whisper_model is None:
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
    return _whisper_model


def update_job(jobs: Dict, job_id: str, **kwargs):
    if job_id in jobs:
        jobs[job_id].update(kwargs)


def run_ffmpeg(cmd: list, timeout: int = 600) -> tuple:
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        return result.returncode == 0, result.stderr
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


def download_youtube(url: str, output_dir: Path, job_id: str, jobs: Dict) -> Optional[Path]:
    update_job(jobs, job_id, message="Downloading YouTube video...", progress=8)

    ydl_opts = {
        "format": "best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
        "outtmpl": str(output_dir / "source.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        for f in sorted(output_dir.iterdir()):
            if f.stem == "source":
                return f
    except Exception as e:
        update_job(jobs, job_id, status="error", error=f"Download failed: {e}")
        return None

    update_job(jobs, job_id, status="error", error="Download failed: file not found after download")
    return None


def extract_audio(video_path: Path, output_dir: Path) -> Optional[Path]:
    audio_path = output_dir / "audio.wav"
    ok, err = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-ac", "1", "-ar", "16000",
        "-vn", str(audio_path), "-y",
    ])
    return audio_path if ok and audio_path.exists() else None


def get_video_info(video_path: Path) -> Dict:
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_streams", "-show_format",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        data = json.loads(result.stdout)
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video":
                return {
                    "width": int(stream.get("width", 1920)),
                    "height": int(stream.get("height", 1080)),
                    "duration": float(data.get("format", {}).get("duration", 0)),
                }
    except Exception:
        pass
    return {"width": 1920, "height": 1080, "duration": 0}


def create_srt(words: List[Dict], srt_path: Path, time_offset: float = 0.0):
    def ts(t: float) -> str:
        t = max(0.0, t)
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        ms = int((t % 1) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines = []
    for i, w in enumerate(words):
        start = max(0.0, w["start"] - time_offset)
        end = max(start + 0.1, w["end"] - time_offset)
        text = w["word"].strip().upper()
        if not text:
            continue
        lines.append(f"{i + 1}")
        lines.append(f"{ts(start)} --> {ts(end)}")
        lines.append(text)
        lines.append("")

    srt_path.write_text("\n".join(lines), encoding="utf-8")


def cut_clip(source: Path, start: float, end: float, out: Path) -> bool:
    duration = end - start
    ok, err = run_ffmpeg([
        "ffmpeg", "-ss", str(start), "-i", str(source),
        "-t", str(duration),
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-avoid_negative_ts", "make_zero",
        str(out), "-y",
    ])
    return ok and out.exists()


def make_portrait(source: Path, out: Path) -> bool:
    info = get_video_info(source)
    w, h = info["width"], info["height"]

    aspect = w / h if h > 0 else 1.0
    target_aspect = 9 / 16

    if aspect > target_aspect:
        target_w = int(h * 9 / 16)
        target_w = target_w if target_w % 2 == 0 else target_w - 1
        x_off = int((w - target_w) / 2)
        vf = f"crop={target_w}:{h}:{x_off}:0,scale=1080:1920"
    elif aspect < target_aspect:
        target_h = int(w * 16 / 9)
        target_h = target_h if target_h % 2 == 0 else target_h - 1
        y_off = int((h - target_h) / 2)
        vf = f"crop={w}:{target_h}:0:{y_off},scale=1080:1920"
    else:
        vf = "scale=1080:1920"

    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(source),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        str(out), "-y",
    ])
    return ok and out.exists()


def burn_captions(source: Path, srt_path: Path, out: Path) -> bool:
    style = (
        "FontName=Arial,FontSize=16,Bold=1,Alignment=2,"
        "MarginV=80,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=3,Shadow=1,"
        "BorderStyle=1"
    )
    srt_escaped = str(srt_path).replace("\\", "/").replace(":", "\\:")
    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(source),
        "-vf", f"subtitles={srt_escaped}:force_style='{style}'",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        str(out), "-y",
    ])
    return ok and out.exists()


def extract_thumbnail(clip_path: Path) -> Optional[Path]:
    thumb = clip_path.with_suffix(".jpg")
    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(clip_path),
        "-ss", "00:00:01.000",
        "-vframes", "1",
        "-q:v", "3",
        str(thumb), "-y",
    ])
    return thumb if ok and thumb.exists() else None


HOOK_LINES = [
    "You won't believe what happens here...",
    "This is the moment everyone's talking about.",
    "Most people miss this. Don't be one of them.",
    "The truth nobody talks about.",
    "This changes everything you thought you knew.",
]

TITLE_TEMPLATES = [
    "The moment that went viral 🔥",
    "Nobody talks about this...",
    "This is why everyone is watching",
    "You need to hear this",
    "The truth finally revealed",
]


def generate_metadata(text: str, index: int) -> tuple:
    text_lower = text.lower()

    if "?" in text:
        questions = re.findall(r"[A-Z][^.!?]{10,80}\?", text)
        title = questions[0][:70] if questions else TITLE_TEMPLATES[index % len(TITLE_TEMPLATES)]
    elif any(kw in text_lower for kw in ["secret", "truth", "actually", "real"]):
        title = "The Truth They Don't Want You To Know 👀"
    elif any(kw in text_lower for kw in ["never", "always", "everyone", "nobody"]):
        title = "What Nobody Tells You About This 🤯"
    elif any(kw in text_lower for kw in ["amazing", "incredible", "insane", "crazy"]):
        title = "This Is Absolutely Insane 🔥"
    else:
        title = TITLE_TEMPLATES[index % len(TITLE_TEMPLATES)]

    hook = HOOK_LINES[index % len(HOOK_LINES)]
    snippet = " ".join(text.split()[:20])
    description = f'"{snippet}..." Watch the full video for more! #shorts #viral #trending #fyp'

    return title, hook, description


def process_video(job_id: str, source_type: str, source: str, jobs: Dict):
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        if source_type == "youtube":
            update_job(jobs, job_id, status="downloading", message="Downloading YouTube video...", progress=5)
            video_path = download_youtube(source, job_dir, job_id, jobs)
            if not video_path:
                return
        else:
            video_path = Path(source)
            if not video_path.exists():
                update_job(jobs, job_id, status="error", error="Uploaded file not found")
                return

        update_job(jobs, job_id, status="transcribing", message="Extracting audio...", progress=15)
        audio_path = extract_audio(video_path, job_dir)
        if not audio_path:
            update_job(jobs, job_id, status="error", error="Failed to extract audio. Is the video file valid?")
            return

        update_job(jobs, job_id, message="Transcribing with Whisper AI (may take a few minutes)...", progress=22)

        model = get_model()
        segments_gen, info = model.transcribe(str(audio_path), word_timestamps=True, language=None)

        all_segments = []
        all_words: List[Dict] = []
        for seg in segments_gen:
            all_segments.append(seg)
            if seg.words:
                for word in seg.words:
                    all_words.append({"start": word.start, "end": word.end, "word": word.word})

        if not all_segments:
            update_job(jobs, job_id, status="error", error="No speech detected in the video.")
            return

        update_job(jobs, job_id, status="detecting", message="Analyzing for viral moments...", progress=52)

        viral_moments = detect_viral_moments(all_segments, num_clips=4)
        if not viral_moments:
            update_job(jobs, job_id, status="error", error="Video is too short to extract clips (need 30s+ segments).")
            return

        update_job(jobs, job_id, message=f"Found {len(viral_moments)} viral moments. Creating clips...", progress=58)

        clips = []
        total = len(viral_moments)

        for i, (start, end, score, text) in enumerate(viral_moments):
            base_progress = 58 + int((i / total) * 38)
            update_job(jobs, job_id, status="clipping", message=f"Processing clip {i+1}/{total}...", progress=base_progress)

            clip_name = f"clip_{i}"
            raw = job_dir / f"{clip_name}_raw.mp4"
            portrait = job_dir / f"{clip_name}_portrait.mp4"
            final = job_dir / f"{clip_name}.mp4"

            if not cut_clip(video_path, start, end, raw):
                continue

            if not make_portrait(raw, portrait):
                portrait = raw

            clip_words = [
                w for w in all_words
                if w["start"] >= start - 0.5 and w["end"] <= end + 0.5
            ]

            if clip_words:
                srt_path = job_dir / f"{clip_name}.srt"
                create_srt(clip_words, srt_path, time_offset=start)
                if not burn_captions(portrait, srt_path, final):
                    final = portrait
            else:
                if portrait.exists() and portrait != final:
                    shutil.copy(str(portrait), str(final))
                elif not portrait.exists():
                    final = raw

            for tmp in [raw, portrait]:
                try:
                    if tmp.exists() and tmp != final:
                        tmp.unlink()
                except Exception:
                    pass

            if not final.exists():
                continue

            thumb = extract_thumbnail(final)
            title, hook, description = generate_metadata(text, i)

            clips.append({
                "id": clip_name,
                "title": title,
                "hook": hook,
                "description": description,
                "start": round(start, 1),
                "end": round(end, 1),
                "duration": round(end - start, 1),
                "filename": final.name,
                "thumbnail": thumb.name if thumb else None,
            })

        if not clips:
            update_job(jobs, job_id, status="error", error="Failed to create any clips. Check if ffmpeg is installed.")
            return

        update_job(jobs, job_id, status="done", message=f"Done! Created {len(clips)} Short(s).", progress=100, clips=clips)

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        update_job(jobs, job_id, status="error", error=str(e), traceback=tb)
