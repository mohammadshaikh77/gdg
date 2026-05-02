"""
AI Horror Mode Pipeline
  1. Script   — Gemini AI → 60-90 sec horror story broken into scenes
  2. Images   — Pollinations.ai (free, no key) per scene
  3. Voice    — gTTS (free) full narration
  4. Video    — FFmpeg: images + voice + captions → portrait MP4
"""

import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests
from gtts import gTTS

WORK_DIR = Path("/tmp/clipforge_horror")
WORK_DIR.mkdir(parents=True, exist_ok=True)

_jobs: Dict[str, Any] = {}
_lock = threading.Lock()


# ─── helpers ──────────────────────────────────────────────────────────────────

def _update(jobs: Dict, job_id: str, **kw):
    with _lock:
        if job_id in jobs:
            jobs[job_id].update(kw)


def _run(cmd: List[str], cwd: Optional[Path] = None, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def _audio_duration(path: Path) -> float:
    r = _run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        return float(r.stdout.strip())
    except Exception:
        return 4.0


# ─── Step 1: Script via Gemini ────────────────────────────────────────────────

def _call_gemini(prompt: str) -> str:
    base_url = os.getenv("AI_INTEGRATIONS_GEMINI_BASE_URL", "").rstrip("/")
    api_key  = os.getenv("AI_INTEGRATIONS_GEMINI_API_KEY", "")
    if not base_url:
        raise RuntimeError("Gemini AI integration not configured.")
    url = f"{base_url}/models/gemini-2.5-flash:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 8192, "temperature": 0.95},
    }
    r = requests.post(url, headers=headers, json=body, timeout=90)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _generate_script(topic: str) -> List[Dict]:
    """Returns list of {scene_number, scene_text, image_prompt, duration_hint}."""
    prompt = f"""You are a master horror storyteller for YouTube Shorts.
Generate a 60–90 second horror story about: "{topic}"

RULES:
- 8 to 10 scenes total
- Each scene is 1-3 short, intense sentences (spoken aloud in ~5-8 seconds)
- Escalate dread: Hook → Build-up → Twist → Peak → Ending
- Sentences must be punchy, atmospheric, visceral
- Each scene needs a vivid image_prompt for an AI image generator

Return ONLY valid JSON array, no markdown fences, no commentary:
[
  {{
    "scene_number": 1,
    "scene_text": "Two sentences of narration for this scene.",
    "image_prompt": "horror image description, dark cinematic, realistic shadows"
  }},
  ...
]"""
    raw = _call_gemini(prompt)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    return json.loads(raw)


# ─── Step 2: Images via Pollinations.ai ───────────────────────────────────────

def _fetch_image(prompt: str, out_path: Path, seed: int = 42, retries: int = 3):
    horror_prompt = f"dark horror cinematic {prompt}, shadowy, high contrast, volumetric lighting, scary, photorealistic, 4k"
    encoded = urllib.parse.quote(horror_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=720&height=1280&seed={seed}&model=flux&nologo=true&enhance=true"
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=90, stream=True)
            r.raise_for_status()
            out_path.write_bytes(r.content)
            if out_path.stat().st_size > 5000:
                return True
        except Exception as e:
            if attempt == retries - 1:
                raise
            time.sleep(2)
    return False


def _make_fallback_image(text: str, out_path: Path, index: int):
    """Generate a dark fallback frame using FFmpeg if Pollinations fails."""
    colors = ["#0a0a0f", "#1a0011", "#00100a", "#0a000a", "#110000"]
    color = colors[index % len(colors)]
    safe = text[:40].replace("'", "").replace('"', '').replace(':', ' ').replace('\\', '')
    _run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"color=c={color}:size=720x1280:rate=1",
        "-t", "1",
        "-vf", f"drawtext=text='{safe}':fontsize=28:fontcolor=0xAA0000:x=(w-text_w)/2:y=h/2:borderw=2:bordercolor=black",
        "-frames:v", "1", str(out_path),
    ])


# ─── Step 3: Voice via gTTS ───────────────────────────────────────────────────

def _generate_voice(text: str, out_path: Path):
    tts = gTTS(text=text, lang="en", slow=True, tld="co.uk")
    tts.save(str(out_path))


# ─── Step 4: Per-scene video clip ─────────────────────────────────────────────

def _make_scene_clip(
    image_path: Path,
    audio_path: Path,
    caption: str,
    out_path: Path,
    scene_idx: int,
):
    dur = _audio_duration(audio_path) + 0.4
    safe_caption = (
        caption.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace(":", "\\:")
                .replace("%", "\\%")
    )
    # Wrap long captions at ~40 chars
    words = safe_caption.split()
    lines, line = [], []
    for w in words:
        line.append(w)
        if len(" ".join(line)) > 38:
            lines.append(" ".join(line))
            line = []
    if line:
        lines.append(" ".join(line))
    wrapped = "\\n".join(lines)

    zoom_speed = 0.0008 + (scene_idx % 3) * 0.0003

    vf = (
        f"scale=720:1280:force_original_aspect_ratio=increase,"
        f"crop=720:1280,"
        f"zoompan=z='min(zoom+{zoom_speed},1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=720x1280,"
        f"vignette=PI/4,"
        f"eq=brightness=-0.08:contrast=1.25:saturation=0.55,"
        f"drawtext=text='{wrapped}':"
        f"fontsize=38:fontcolor=white:borderw=3:bordercolor=0x000000AA:"
        f"x=(w-text_w)/2:y=h-th-120:line_spacing=10"
    )

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-t", str(dur),
        "-pix_fmt", "yuv420p",
        "-shortest",
        str(out_path),
    ]
    result = _run(cmd, timeout=180)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg scene clip failed:\n{result.stderr[:500]}")


# ─── Step 5: Concatenate all clips ────────────────────────────────────────────

def _concat_clips(clip_paths: List[Path], out_path: Path):
    list_file = out_path.parent / "concat_list.txt"
    list_file.write_text("\n".join(f"file '{p}'" for p in clip_paths))
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(out_path),
    ]
    result = _run(cmd, timeout=300)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg concat failed:\n{result.stderr[:500]}")


# ─── Main pipeline ────────────────────────────────────────────────────────────

def run_horror(job_id: str, topic: str, jobs: Dict):
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    def upd(**kw):
        _update(jobs, job_id, **kw)

    try:
        # ── 1. Generate script ────────────────────────────────────────────
        upd(status="scripting", message="Generating horror script with AI…", progress=5)
        scenes = _generate_script(topic)
        if not scenes:
            raise RuntimeError("AI returned empty script.")
        upd(scenes=scenes, message=f"Script ready — {len(scenes)} scenes.", progress=15)

        # ── 2. Generate images in parallel ────────────────────────────────
        upd(status="images", message="Creating AI horror images (parallel)…", progress=18)
        from concurrent.futures import ThreadPoolExecutor, as_completed
        image_paths: List[Optional[Path]] = [None] * len(scenes)

        def _fetch_scene_image(idx_scene):
            idx, scene = idx_scene
            img_path = job_dir / f"scene_{idx}.jpg"
            try:
                _fetch_image(scene["image_prompt"], img_path, seed=idx * 7 + 42)
            except Exception:
                _make_fallback_image(scene["scene_text"][:40], img_path, idx)
            return idx, img_path

        done_count = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(_fetch_scene_image, (i, s)): i for i, s in enumerate(scenes)}
            for fut in as_completed(futs):
                idx, img_path = fut.result()
                image_paths[idx] = img_path
                done_count += 1
                upd(message=f"Images: {done_count}/{len(scenes)} done…",
                    progress=18 + int(done_count / len(scenes) * 30))

        # ── 3. Generate voice per scene ───────────────────────────────────
        upd(status="voice", message="Generating voice narration…", progress=50)
        audio_paths: List[Path] = []
        for i, scene in enumerate(scenes):
            audio_path = job_dir / f"scene_{i}.mp3"
            upd(message=f"Generating voice for scene {i+1}/{len(scenes)}…", progress=50 + int(i / len(scenes) * 20))
            _generate_voice(scene["scene_text"], audio_path)
            audio_paths.append(audio_path)

        # ── 4. Build per-scene video clips ────────────────────────────────
        upd(status="rendering", message="Rendering video clips…", progress=72)
        clip_paths: List[Path] = []
        for i, (img, aud, scene) in enumerate(zip(image_paths, audio_paths, scenes)):
            clip_path = job_dir / f"clip_{i}.mp4"
            upd(message=f"Rendering scene {i+1}/{len(scenes)}…", progress=72 + int(i / len(scenes) * 20))
            _make_scene_clip(img, aud, scene["scene_text"], clip_path, i)
            clip_paths.append(clip_path)

        # ── 5. Concatenate ────────────────────────────────────────────────
        upd(status="finalizing", message="Finalizing horror video…", progress=93)
        final_path = job_dir / "horror_final.mp4"
        _concat_clips(clip_paths, final_path)

        if not final_path.exists() or final_path.stat().st_size < 50_000:
            raise RuntimeError("Final video is missing or too small.")

        upd(
            status="done",
            message="Horror video ready!",
            progress=100,
            video_file=f"horror-media/{job_id}/horror_final.mp4",
        )

    except Exception as exc:
        import traceback
        upd(status="error", error=str(exc), traceback=traceback.format_exc(), progress=0)
