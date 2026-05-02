"""
AI Horror Mode Pipeline — v2
  1. Script   — Gemini AI → 6 tight horror scenes (≤55 sec total)
  2. Images   — Pollinations.ai Flux (free, parallel)
  3. Voice    — gTTS + FFmpeg possessed FX (pitch-down, echo, tremolo)
  4. Video    — FFmpeg: full-frame images + ken burns + horror grade + captions
"""

import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from gtts import gTTS

WORK_DIR = Path("/tmp/clipforge_horror")
WORK_DIR.mkdir(parents=True, exist_ok=True)

_lock = threading.Lock()
FPS = 25


# ─── helpers ──────────────────────────────────────────────────────────────────

def _upd(jobs: Dict, job_id: str, **kw):
    with _lock:
        if job_id in jobs:
            jobs[job_id].update(kw)


def _run(cmd: List[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _audio_duration(path: Path) -> float:
    r = _run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        return float(r.stdout.strip())
    except Exception:
        return 5.0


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
        "generationConfig": {"maxOutputTokens": 4096, "temperature": 1.0},
    }
    r = requests.post(url, headers=headers, json=body, timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _generate_script(topic: str) -> List[Dict]:
    """6 scenes → ~50 sec YouTube Short."""
    prompt = f"""You are a master horror narrator for YouTube Shorts.
Write a horror story about: "{topic}"

STRICT RULES:
- EXACTLY 6 scenes, no more
- Each scene_text = 1-2 SHORT punchy sentences (8-12 words max per sentence)
- Total read-aloud time must be under 50 seconds
- Escalate: Hook → Dread → Twist → Terror → Peak → Chilling End
- Make it VISCERAL, ATMOSPHERIC, SPECIFIC

Return ONLY valid JSON — no markdown fences, no extra text:
[
  {{
    "scene_number": 1,
    "scene_text": "Short intense sentence. Maybe one more.",
    "image_prompt": "ultra-detailed horror scene description for image AI"
  }}
]"""
    raw = _call_gemini(prompt).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    scenes = json.loads(raw)
    return scenes[:6]   # hard cap at 6


# ─── Step 2: Horror images via Pollinations.ai ────────────────────────────────

def _fetch_image(prompt: str, out_path: Path, seed: int = 42):
    """Download a 720×1280 horror image. Sequential retries with backoff."""
    full_prompt = (
        f"dark horror cinematic photography, {prompt}, "
        "dramatic shadows, volumetric fog, high contrast, "
        "photorealistic, 4k, terrifying atmosphere, "
        "deep blacks, blood red highlights"
    )
    encoded = urllib.parse.quote(full_prompt)
    base_url = "https://image.pollinations.ai/prompt/"
    # Try up to 5 times; vary seed on each retry so Pollinations treats it fresh
    for attempt in range(5):
        attempt_seed = seed + attempt * 31
        url = (
            f"{base_url}{encoded}"
            f"?width=720&height=1280&seed={attempt_seed}&model=flux&nologo=true"
        )
        try:
            r = requests.get(url, timeout=150, stream=False)
            r.raise_for_status()
            data = r.content
            # valid JPEG/PNG ≥ 15 KB means real generated image
            if len(data) > 15_000 and data[:2] in (b'\xff\xd8', b'\x89P'):
                out_path.write_bytes(data)
                return True
        except Exception:
            pass
        wait = 8 + attempt * 5   # 8s, 13s, 18s, 23s, 28s
        time.sleep(wait)
    return False


def _fallback_image(caption: str, out_path: Path, idx: int):
    """Pure FFmpeg dark horror frame as fallback."""
    colors = ["0x0a0005", "0x050010", "0x100005", "0x050808", "0x080002", "0x02000a"]
    bg = colors[idx % len(colors)]
    safe = caption[:50].replace("'", "").replace(":", " ").replace("\\", "")
    _run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c={bg}:size=720x1280:rate=1",
        "-t", "1",
        "-vf", (
            f"drawtext=text='⚠ image unavailable':fontsize=24:"
            f"fontcolor=0x880000:x=(w-text_w)/2:y=h/2"
        ),
        "-frames:v", "1", str(out_path),
    ], timeout=30)


# ─── Step 3: Possessed voice ──────────────────────────────────────────────────

def _generate_possessed_voice(text: str, out_path: Path):
    """gTTS → FFmpeg horror FX: pitch-down + echo + tremolo + lowpass."""
    raw_mp3 = out_path.with_suffix(".raw.mp3")
    # Generate normal voice first
    tts = gTTS(text=text, lang="en", slow=False, tld="com")
    tts.save(str(raw_mp3))

    # Apply possessed audio chain:
    # 1. asetrate: lowers pitch by resampling
    # 2. aresample: restore sample rate
    # 3. atempo: slow it down slightly (creepier)
    # 4. aecho: add ghost echo/reverb
    # 5. tremolo: wobble effect
    # 6. lowpass: cut highs = muffled otherworldly tone
    audio_filter = (
        "asetrate=44100*0.82,"
        "aresample=44100,"
        "atempo=0.92,"
        "aecho=0.75:0.85:90:0.3,"
        "tremolo=f=3.5:d=0.25,"
        "lowpass=f=5000"
    )
    result = _run([
        "ffmpeg", "-y", "-i", str(raw_mp3),
        "-af", audio_filter,
        "-ar", "44100",
        str(out_path),
    ], timeout=60)
    raw_mp3.unlink(missing_ok=True)
    if not out_path.exists() or out_path.stat().st_size < 1000:
        # fallback: just use unprocessed voice
        tts2 = gTTS(text=text, lang="en", slow=True, tld="co.uk")
        tts2.save(str(out_path))


# ─── Step 4: Compose each scene video ─────────────────────────────────────────

def _split_caption(text: str, max_chars: int = 34) -> list:
    """Split caption into ≤2 lines of max_chars each. Returns list[str]."""
    def _esc(s):
        return (
            s.replace("\\", "")
             .replace("'",  "\u2019")
             .replace(":",  " -")
             .replace("%",  " pct")
             .replace("[",  "(").replace("]", ")")
             .replace("\n", " ")
        )
    safe = _esc(text.strip())
    words = safe.split()
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        if len(test) > max_chars and cur:
            lines.append(" ".join(cur))
            cur = [w]
            if len(lines) == 2:
                break          # cap at 2 lines
        else:
            cur.append(w)
    if cur and len(lines) < 2:
        lines.append(" ".join(cur))
    return lines[:2]


def _make_scene_clip(
    image_path: Path,
    audio_path: Path,
    caption: str,
    out_path: Path,
    scene_idx: int,
):
    dur = _audio_duration(audio_path) + 0.5
    total_frames = max(FPS, int(dur * FPS))

    # Alternate zoom direction per scene for variety
    if scene_idx % 2 == 0:
        zoom_expr = f"if(eq(on,1),1.0,zoom+0.0006)"
        x_expr    = "iw/2-(iw/zoom/2)"
        y_expr    = "ih/2-(ih/zoom/2)"
    else:
        zoom_expr = f"if(eq(on,1),1.06,zoom+0.0006)"
        x_expr    = "iw/2-(iw/zoom/2)"
        y_expr    = "ih*0.45-(ih/zoom/2)"

    cap_lines = _split_caption(caption)

    # Build one drawtext per line, stacked from the bottom
    # Line 2 (bottom): y = h - 70
    # Line 1 (above):  y = h - 70 - fontsize - 8
    font_size = 44
    line_h    = font_size + 8
    dt_common = (
        f"fontsize={font_size}:fontcolor=white@0.96:"
        f"borderw=4:bordercolor=0x000000DD:"
        f"shadowx=3:shadowy=3:shadowcolor=0x8B0000CC:"
        f"x=(w-text_w)/2"
    )
    drawtext_filters = []
    for li, line in enumerate(reversed(cap_lines)):   # bottom-up
        y_pos = 70 + li * line_h
        drawtext_filters.append(
            f"drawtext=text='{line}':{dt_common}:y=h-{y_pos}"
        )

    # Horror color grade: desaturate + boost contrast + faint red tint
    vf_parts = [
        "scale=720:1280:force_original_aspect_ratio=increase",
        "crop=720:1280",
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s=720x1280",
        "fps=25",
        "eq=contrast=1.2:brightness=-0.04:saturation=0.6:gamma_r=1.05:gamma_b=0.92",
        "vignette=PI/4",
        f"fade=t=in:st=0:d=0.4:color=black",
    ] + drawtext_filters

    vf = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", str(FPS), "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k",
        "-t", str(dur),
        "-pix_fmt", "yuv420p",
        "-shortest",
        str(out_path),
    ]
    result = _run(cmd, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"Scene clip failed (scene {scene_idx}):\n{result.stderr[-400:]}")


# ─── Step 5: Concat + add horror atmosphere ───────────────────────────────────

def _concat_clips(clip_paths: List[Path], out_path: Path):
    list_file = out_path.parent / "concat_list.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths))
    result = _run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c", "copy", str(out_path),
    ], timeout=180)
    if result.returncode != 0:
        raise RuntimeError(f"Concat failed:\n{result.stderr[-400:]}")


# ─── Main pipeline ────────────────────────────────────────────────────────────

def run_horror(job_id: str, topic: str, jobs: Dict):
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    def upd(**kw):
        _upd(jobs, job_id, **kw)

    try:
        # ── 1. Script ─────────────────────────────────────────────────────
        upd(status="scripting", message="Writing horror script with AI…", progress=5)
        scenes = _generate_script(topic)
        if not scenes:
            raise RuntimeError("AI returned empty script.")
        upd(scenes=scenes, message=f"Script ready — {len(scenes)} scenes.", progress=15)

        # ── 2. Images sequentially (Pollinations rate-limit friendly) ────
        upd(status="images", message="Generating horror images…", progress=16)
        image_paths: List[Path] = []

        for i, scene in enumerate(scenes):
            upd(
                message=f"Generating image {i+1}/{len(scenes)}…",
                progress=16 + int(i / len(scenes) * 29),
            )
            p = job_dir / f"scene_{i}.jpg"
            ok = _fetch_image(scene["image_prompt"], p, seed=i * 37 + 101)
            if not ok:
                _fallback_image(scene["scene_text"], p, i)
            image_paths.append(p)
            if i < len(scenes) - 1:
                time.sleep(3)  # brief pause between requests

        # ── 3. Possessed voice per scene ─────────────────────────────────
        upd(status="voice", message="Generating possessed voice…", progress=46)
        audio_paths: List[Path] = []
        for i, scene in enumerate(scenes):
            p = job_dir / f"scene_{i}_voice.mp3"
            upd(
                message=f"Possessed voice: scene {i+1}/{len(scenes)}…",
                progress=46 + int(i / len(scenes) * 18),
            )
            _generate_possessed_voice(scene["scene_text"], p)
            audio_paths.append(p)

        # ── 4. Render scene clips ─────────────────────────────────────────
        upd(status="rendering", message="Rendering scenes…", progress=65)
        clip_paths: List[Path] = []
        for i, (img, aud, scene) in enumerate(zip(image_paths, audio_paths, scenes)):
            cp = job_dir / f"clip_{i}.mp4"
            upd(
                message=f"Rendering scene {i+1}/{len(scenes)}…",
                progress=65 + int(i / len(scenes) * 25),
            )
            _make_scene_clip(img, aud, scene["scene_text"], cp, i)
            clip_paths.append(cp)

        # ── 5. Concat ─────────────────────────────────────────────────────
        upd(status="finalizing", message="Combining scenes…", progress=91)
        final = job_dir / "horror_final.mp4"
        _concat_clips(clip_paths, final)

        if not final.exists() or final.stat().st_size < 100_000:
            raise RuntimeError("Final video too small or missing.")

        # Verify duration
        r = _run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(final)
        ])
        try:
            total_dur = float(r.stdout.strip())
        except Exception:
            total_dur = 0

        upd(
            status="done",
            message=f"Horror video ready! ({total_dur:.0f}s)",
            progress=100,
            video_file=f"horror-media/{job_id}/horror_final.mp4",
            duration=round(total_dur, 1),
        )

    except Exception as exc:
        import traceback
        upd(
            status="error",
            error=str(exc),
            traceback=traceback.format_exc(),
            progress=0,
        )
