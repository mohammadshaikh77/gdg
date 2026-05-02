"""
ClipForge processing pipeline.

Supports: YouTube videos up to 2 hours, live stream VODs, file uploads.
Pipeline per clip: stream-copy cut → visual effects (crop+scale+zoompan+
vignette+color boost) → speed ramp (silence detection) → ASS karaoke
captions → music mix (optional) → Pillow thumbnail → NLTK metadata.
"""

import re
import json
import random
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import yt_dlp
from faster_whisper import WhisperModel

from clip_detector import detect_viral_moments
from caption_gen import create_ass_file
from thumbnail import generate_thumbnail
from metadata_gen import generate_metadata

WORK_DIR = Path(__file__).parent / "output"
MUSIC_DIR = Path(__file__).parent / "music"

_model_lock = threading.Lock()
_whisper_model: Optional[WhisperModel] = None


def get_model() -> WhisperModel:
    global _whisper_model
    with _model_lock:
        if _whisper_model is None:
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
    return _whisper_model


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def update_job(jobs: Dict, job_id: str, **kwargs):
    if job_id in jobs:
        jobs[job_id].update(kwargs)


def run_ffmpeg(cmd: List[str], timeout: int = 1800) -> Tuple[bool, str]:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return result.returncode == 0, result.stderr
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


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


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

COOKIES_PATH = Path(__file__).parent / "youtube_cookies.txt"
_POT_SCRIPT = Path(__file__).parent / "generate_pot.js"
_pot_cache: Dict[str, Any] = {}


def _generate_po_token() -> Dict[str, str]:
    """
    Generate a YouTube PO Token + visitorData via Node.js jsdom.
    Returns {"poToken": "...", "visitorData": "..."} or {} on failure.
    Cache result for 30 minutes to avoid re-generating on every job.
    """
    import time
    now = time.time()
    if _pot_cache.get("expires", 0) > now:
        return _pot_cache.get("data", {})

    try:
        result = subprocess.run(
            ["node", str(_POT_SCRIPT)],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout:
            data = json.loads(result.stdout)
            _pot_cache["data"] = data
            _pot_cache["expires"] = now + 1800  # 30 min TTL
            return data
    except Exception:
        pass
    return {}


def _ytdlp_base_opts(output_dir: Path) -> Dict[str, Any]:
    """
    Base yt-dlp options. Uses android_vr client by default — it bypasses
    YouTube's n-challenge and bot-detection without needing cookies or PO Tokens.
    Cookies are still used when present for age-restricted / private videos.
    """
    opts: Dict[str, Any] = {
        "format": (
            "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]"
            "/bestvideo[height<=1080]+bestaudio"
            "/best[height<=1080]"
            "/best"
        ),
        "outtmpl": str(output_dir / "source.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
        # android_vr bypasses n-challenge; fallback to default auto-selection
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "android", "web"],
            }
        },
        "socket_timeout": 60,
        "retries": 5,
        "fragment_retries": 10,
        "postprocessors": [{
            "key": "FFmpegVideoConvertor",
            "preferedformat": "mp4",
        }],
    }
    if COOKIES_PATH.exists() and COOKIES_PATH.stat().st_size > 0:
        opts["cookiefile"] = str(COOKIES_PATH)
    return opts


def _probe_is_live(url: str) -> bool:
    try:
        opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "extractor_args": {"youtube": {"player_client": ["android_vr"]}},
        }
        if COOKIES_PATH.exists():
            opts["cookiefile"] = str(COOKIES_PATH)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return bool(info.get("is_live", False))
    except Exception:
        return False


def download_youtube(
    url: str, output_dir: Path, job_id: str, jobs: Dict
) -> Optional[Path]:
    update_job(jobs, job_id, message="Downloading video...", progress=5)

    is_live = _probe_is_live(url)
    if is_live:
        update_job(
            jobs, job_id,
            message="Live stream detected — downloading available content...",
            progress=7,
        )

    ydl_opts = _ytdlp_base_opts(output_dir)
    if is_live:
        ydl_opts["live_from_start"] = True

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        # Prefer .mp4 but accept any merged file named "source.*"
        for ext in (".mp4", ".mkv", ".webm", ".mov", ".avi"):
            p = output_dir / f"source{ext}"
            if p.exists():
                return p
        for f in sorted(output_dir.iterdir()):
            if f.stem == "source":
                return f
    except Exception as e:
        update_job(jobs, job_id, status="error", error=f"Download failed: {e}")

    return None


# ---------------------------------------------------------------------------
# Audio extraction
# ---------------------------------------------------------------------------

def extract_audio(video_path: Path, output_dir: Path) -> Optional[Path]:
    audio_path = output_dir / "audio.wav"
    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-ac", "1", "-ar", "16000",
        "-vn", str(audio_path), "-y",
    ], timeout=3600)  # up to 1 h for 2-hour sources
    return audio_path if ok and audio_path.exists() else None


# ---------------------------------------------------------------------------
# Speed ramping
# ---------------------------------------------------------------------------

def _parse_silences(stderr: str) -> List[Tuple[float, float]]:
    starts, ends = [], []
    for line in stderr.split("\n"):
        ms = re.search(r"silence_start:\s*([\d.]+)", line)
        if ms:
            starts.append(float(ms.group(1)))
        me = re.search(r"silence_end:\s*([\d.]+)", line)
        if me:
            ends.append(float(me.group(1)))
    paired = list(zip(starts, ends[: len(starts)]))
    # Only speed up silences longer than 0.4 s
    return [(s, e) for s, e in paired if e - s > 0.4]


def apply_speed_ramp(
    video_path: Path, out_path: Path, duration: float
) -> Tuple[Path, List]:
    """
    Speed up silent segments (1.8×), keep speech at 1×.
    Returns (output_path, speed_map).
    speed_map: list of (seg_start, seg_end, speed) in original-clip time.
    Falls back to returning the original path unchanged if anything fails.
    """
    _, stderr = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-af", "silencedetect=noise=-32dB:duration=0.4",
        "-f", "null", "-",
    ], timeout=60)

    silences = _parse_silences(stderr)
    if not silences:
        return video_path, []

    # Build contiguous segments with per-segment speed
    segments: List[Tuple[float, float, float]] = []
    prev = 0.0
    for si_s, si_e in silences:
        if si_s > prev + 0.05:
            segments.append((prev, si_s, 1.0))
        segments.append((si_s, si_e, 1.8))
        prev = si_e
    if prev < duration - 0.05:
        segments.append((prev, duration, 1.0))

    if not segments:
        return video_path, []

    # Build a filter_complex: trim + setpts/atempo per segment, then concat
    v_parts, a_parts, v_labels, a_labels = [], [], [], []
    for i, (s, e, spd) in enumerate(segments):
        d = max(0.05, e - s)
        pts = 1.0 / spd
        tempo = min(2.0, max(0.5, spd))
        v_parts.append(
            f"[0:v]trim=start={s:.4f}:duration={d:.4f},"
            f"setpts={pts:.6f}*(PTS-STARTPTS)[v{i}]"
        )
        a_parts.append(
            f"[0:a]atrim=start={s:.4f}:duration={d:.4f},"
            f"atempo={tempo:.4f}[a{i}]"
        )
        v_labels.append(f"[v{i}]")
        a_labels.append(f"[a{i}]")

    n = len(segments)
    fc = (
        ";".join(v_parts + a_parts)
        + f";{''.join(v_labels)}concat=n={n}:v=1:a=0[vout]"
        + f";{''.join(a_labels)}concat=n={n}:v=0:a=1[aout]"
    )

    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        str(out_path), "-y",
    ], timeout=600)

    if ok and out_path.exists():
        return out_path, segments
    return video_path, []


# ---------------------------------------------------------------------------
# Visual effects
# ---------------------------------------------------------------------------

def _build_crop_filter(width: int, height: int) -> str:
    """Center-crop to 9:16 portrait."""
    target_aspect = 9 / 16
    actual_aspect = width / max(height, 1)

    if actual_aspect > target_aspect:
        crop_w = int(height * 9 / 16)
        crop_w -= crop_w % 2
        x_off = (width - crop_w) // 2
        return f"crop={crop_w}:{height}:{x_off}:0"
    elif actual_aspect < target_aspect:
        crop_h = int(width * 16 / 9)
        crop_h -= crop_h % 2
        y_off = (height - crop_h) // 2
        return f"crop={width}:{crop_h}:0:{y_off}"
    else:
        return f"crop={width}:{height}:0:0"


def apply_visual_effects(video_path: Path, out_path: Path) -> bool:
    """
    Single ffmpeg pass:
      crop (9:16 centre) → scale to 1210×2150 (12 % over-scale) →
      crop back to 1080×1920 (punch-zoom look, CPU-fast) →
      vignette PI/4 → eq (contrast 1.1, saturation 1.4)

    Using over-scale + centre-crop is visually identical to a static zoompan
    but completes in seconds instead of minutes on CPU.
    """
    info = get_video_info(video_path)
    crop = _build_crop_filter(info["width"], info["height"])

    # 12 % punch-zoom: scale to 1210×2150, crop centre to 1080×1920
    # (1210-1080)//2 = 65 px each side, (2150-1920)//2 = 115 px top/bottom
    vf = (
        f"{crop},"
        f"scale=1210:2150,"
        f"crop=1080:1920:65:115,"
        f"vignette=PI/4,"
        f"eq=contrast=1.1:saturation=1.4"
    )

    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-c:a", "aac", "-b:a", "128k",
        str(out_path), "-y",
    ], timeout=600)

    if not ok or not out_path.exists():
        # Fallback: plain crop + scale only
        vf_plain = f"{crop},scale=1080:1920"
        ok, _ = run_ffmpeg([
            "ffmpeg", "-i", str(video_path),
            "-vf", vf_plain,
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k",
            str(out_path), "-y",
        ], timeout=300)

    return ok and out_path.exists()


# ---------------------------------------------------------------------------
# Caption burning
# ---------------------------------------------------------------------------

def burn_ass_captions(video_path: Path, ass_path: Path, out_path: Path) -> bool:
    ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
    ok, _ = run_ffmpeg([
        "ffmpeg", "-i", str(video_path),
        "-vf", f"ass={ass_escaped}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-c:a", "copy",
        str(out_path), "-y",
    ], timeout=900)
    return ok and out_path.exists()


# ---------------------------------------------------------------------------
# Music mixing
# ---------------------------------------------------------------------------

def mix_music(video_path: Path, out_path: Path, duration: float) -> bool:
    """
    Mix a random MP3 from music/ at low volume (12 %).
    If music/ is empty or missing, returns False silently.
    """
    if not MUSIC_DIR.exists():
        return False
    mp3s = list(MUSIC_DIR.glob("*.mp3")) + list(MUSIC_DIR.glob("*.MP3"))
    if not mp3s:
        return False

    music = random.choice(mp3s)
    fade_start = max(0.0, duration - 2.0)

    ok, _ = run_ffmpeg([
        "ffmpeg",
        "-i", str(video_path),
        "-stream_loop", "-1", "-i", str(music),
        "-filter_complex",
        (
            f"[1:a]volume=0.12,atrim=duration={duration:.2f},"
            f"afade=t=out:st={fade_start:.2f}:d=2[music];"
            f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=3[aout]"
        ),
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "128k",
        str(out_path), "-y",
    ], timeout=300)
    return ok and out_path.exists()


# ---------------------------------------------------------------------------
# Per-clip pipeline
# ---------------------------------------------------------------------------

def process_clip(
    source_video: Path,
    start: float,
    end: float,
    all_words: List[Dict],
    job_dir: Path,
    clip_name: str,
) -> Optional[Path]:
    duration = max(0.5, end - start)

    # 1. Stream-copy cut — fast, no re-encode
    raw = job_dir / f"{clip_name}_raw.mp4"
    ok, _ = run_ffmpeg([
        "ffmpeg",
        "-ss", str(start),
        "-i", str(source_video),
        "-t", str(duration),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        str(raw), "-y",
    ], timeout=120)
    if not ok or not raw.exists():
        return None

    # 2. Visual effects (crop + scale + punch-zoom + vignette + color boost)
    effects = job_dir / f"{clip_name}_effects.mp4"
    if not apply_visual_effects(raw, effects):
        effects = raw

    # 3. ASS karaoke captions — burn BEFORE speed ramp so they stay in sync.
    #    The speed ramp compresses both audio and the burned-in captions together,
    #    guaranteeing the text always matches what is being said.
    clip_words = [
        w for w in all_words
        if w["start"] >= start - 0.3 and w["end"] <= end + 0.3
    ]
    ass_path = job_dir / f"{clip_name}.ass"
    captioned = job_dir / f"{clip_name}_cap.mp4"
    if clip_words:
        has_captions = create_ass_file(
            clip_words,
            ass_path,
            time_offset=start,
            speed_map=[],   # no speed map needed — ramp comes AFTER
        )
        if has_captions and ass_path.exists():
            if not burn_ass_captions(effects, ass_path, captioned):
                captioned = effects
        else:
            captioned = effects
    else:
        captioned = effects

    # 4. Speed ramp — applied to the already-captioned clip.
    #    Captions are now pixels, so they get sped up with the video.
    ramped = job_dir / f"{clip_name}_ramped.mp4"
    ramped_path, _ = apply_speed_ramp(captioned, ramped, duration)

    working_duration = get_video_info(ramped_path).get("duration", duration)

    # 5. Mix background music (no-op if music/ is empty)
    music_out = job_dir / f"{clip_name}.mp4"
    if not mix_music(ramped_path, music_out, working_duration):
        shutil.copy(str(ramped_path), str(music_out))

    # Cleanup intermediates
    for tmp in [raw, effects, captioned, ramped]:
        try:
            if tmp.exists() and tmp != music_out:
                tmp.unlink()
        except Exception:
            pass

    return music_out if music_out.exists() else None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def process_video(job_id: str, source_type: str, source: str, jobs: Dict):
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        # ── 1. Acquire source video ────────────────────────────────────────
        if source_type == "youtube":
            update_job(jobs, job_id,
                       status="downloading",
                       message="Starting download...",
                       progress=4)
            video_path = download_youtube(source, job_dir, job_id, jobs)
            if not video_path:
                return
            update_job(jobs, job_id, message="Download complete.", progress=12)
        else:
            video_path = Path(source)
            if not video_path.exists():
                update_job(jobs, job_id, status="error",
                           error="Uploaded file not found.")
                return

        # ── 2. Extract audio ───────────────────────────────────────────────
        update_job(jobs, job_id,
                   status="transcribing",
                   message="Extracting audio track...",
                   progress=14)
        audio_path = extract_audio(video_path, job_dir)
        if not audio_path:
            update_job(jobs, job_id, status="error",
                       error="Failed to extract audio. Is the file a valid video?")
            return

        # ── 3. Whisper transcription ───────────────────────────────────────
        src_duration = get_video_info(video_path).get("duration", 0)
        eta_min = max(1, int(src_duration / 60 * 0.2))
        update_job(
            jobs, job_id,
            message=(
                f"Transcribing with Whisper AI "
                f"(~{eta_min} min estimated for {int(src_duration / 60)} min video)..."
            ),
            progress=18,
        )

        model = get_model()
        segments_gen, _ = model.transcribe(
            str(audio_path),
            word_timestamps=True,
            language=None,
            vad_filter=True,            # skip non-speech for faster processing
            vad_parameters={"min_silence_duration_ms": 300},
        )

        all_segments: List = []
        all_words: List[Dict] = []
        for seg in segments_gen:
            all_segments.append(seg)
            if seg.words:
                for w in seg.words:
                    all_words.append({
                        "start": w.start,
                        "end": w.end,
                        "word": w.word,
                    })

        if not all_segments:
            update_job(jobs, job_id, status="error",
                       error="No speech detected in the video.")
            return

        # ── 4. Detect viral moments ────────────────────────────────────────
        update_job(jobs, job_id,
                   status="detecting",
                   message="Analysing transcript for viral moments...",
                   progress=52)

        viral_moments = detect_viral_moments(
            all_segments,
            all_words=all_words,
            num_clips=4,
            video_path=str(video_path),
        )
        if not viral_moments:
            update_job(jobs, job_id, status="error",
                       error="No suitable segments found. "
                             "Try a longer or more spoken video.")
            return

        update_job(
            jobs, job_id,
            message=f"Found {len(viral_moments)} viral moment(s) — creating clips...",
            progress=58,
        )

        # ── 5. Process each clip ───────────────────────────────────────────
        clips = []
        total = len(viral_moments)

        for i, moment in enumerate(viral_moments):
            start, end, score, text = moment[0], moment[1], moment[2], moment[3]
            hook_sentence = moment[4] if len(moment) > 4 else ""
            score_reason  = moment[5] if len(moment) > 5 else ""

            base_prog = 58 + int((i / total) * 36)
            update_job(jobs, job_id,
                       status="clipping",
                       message=f"Processing clip {i + 1}/{total}...",
                       progress=base_prog)

            clip_name = f"clip_{i}"
            final = process_clip(
                video_path, start, end, all_words, job_dir, clip_name
            )
            if not final or not final.exists():
                continue

            # Thumbnail
            clip_dur = get_video_info(final).get("duration", end - start)
            thumb_path = job_dir / f"{clip_name}.jpg"
            thumb = generate_thumbnail(final, text[:60], thumb_path, clip_dur)

            # Metadata via NLTK
            title, hook, description = generate_metadata(text, i)

            # Use the extracted hook sentence if NLTK hook is generic
            display_hook = hook_sentence if hook_sentence else hook

            clips.append({
                "id": clip_name,
                "title": title,
                "hook": display_hook,
                "description": description,
                "score_pct": int(score * 100),
                "score_reason": score_reason,
                "start": round(start, 1),
                "end": round(end, 1),
                "duration": round(end - start, 1),
                "filename": final.name,
                "thumbnail": thumb.name if thumb and thumb.exists() else None,
            })

        if not clips:
            update_job(jobs, job_id, status="error",
                       error="All clips failed to render. "
                             "Check that ffmpeg is installed correctly.")
            return

        update_job(
            jobs, job_id,
            status="done",
            message=f"Done! Created {len(clips)} Short(s).",
            progress=100,
            clips=clips,
        )

    except Exception as e:
        import traceback
        update_job(
            jobs, job_id,
            status="error",
            error=str(e),
            traceback=traceback.format_exc(),
        )
