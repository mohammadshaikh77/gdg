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
    prompt = f"""You are a master horror story narrator for YouTube Shorts.
Write a flowing, connected horror STORY about: "{topic}"

STRICT RULES:
- EXACTLY 6 scenes, no more
- Each scene_text = MAXIMUM 18 WORDS TOTAL — short, punchy, story-driven
- Use connective storytelling language that flows between scenes: "It started when...", "That changed when...", "Nobody believed him, until...", "What he found next...", "The last thing she saw..."
- Total word count across ALL 6 scenes: 90-108 words MAX (to fit under 55 seconds)
- Story arc: Hook → Rising Dread → First Sign → Twist → Climax → Chilling End
- Sentences CONNECT across scenes — reads as ONE seamless story

PERFECT EXAMPLE — count the words per scene (all ≤18 words):
Scene 1 (16 words): "It started years ago — an escaped patient hiding in the woods, wearing a rabbit costume."
Scene 2 (14 words): "People heard scratching on their car doors. Soft. Slow. Deliberate. Then metal dragging."
Scene 3 (13 words): "An axe. If you stopped to look, you were already too late."
Scene 4 (14 words): "They found cars abandoned — doors open, no signs of struggle. Just one thing."
Scene 5 (11 words): "A single blood-stained rabbit ear. Left behind for whoever dared look."
Scene 6 (12 words): "So if you hear tapping on your window tonight — don't look."

Return ONLY valid JSON — no markdown fences, no extra text:
[
  {{
    "scene_number": 1,
    "scene_text": "Short flowing story sentence — maximum 18 words.",
    "image_prompt": "eerie horror scene description for image AI — visible, atmospheric, not pitch black"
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
        f"eerie horror cinematic scene, {prompt}, "
        "atmospheric misty lighting, visible details, moody color palette, "
        "photorealistic, 4k, creepy atmosphere, "
        "soft ambient light, desaturated tones, subtle fog, cinematic framing"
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


# ─── Background music (ambient horror) ────────────────────────────────────────

CREEPY_MUSIC_URL = "https://cdn.pixabay.com/download/audio/2022/03/24/audio_1e44dccb1e.mp3"  # "Ambient Dark" style
# Fallback: use Pixabay API to search for creepy ambient music

def _get_or_cache_bg_music(cache_dir: Path) -> Optional[Path]:
    """Download and cache a creepy ambient music track."""
    music_path = cache_dir / "bg_music.mp3"
    if music_path.exists() and music_path.stat().st_size > 100_000:
        return music_path
    
    # Try to fetch creepy ambient music
    try:
        import requests
        # Pixabay has royalty-free creepy/horror music
        pix_key = os.getenv("PIXABAY_API_KEY", "")
        if pix_key:
            search_url = f"https://pixabay.com/api/videos/?key={pix_key}&q=creepy+ambient+horror&order=relevance&per_page=1"
            r = requests.get(search_url, timeout=10)
            data = r.json()
            if data.get("videos"):
                # Get a creepy sound track
                search_url = f"https://pixabay.com/api/?key={pix_key}&q=dark+ambient&type=all&order=relevance&per_page=1"
                r = requests.get(search_url, timeout=10)
                if r.status_code == 200:
                    pass  # Pixabay music API is limited; fallback to generated tone
    except Exception:
        pass
    
    # Fallback: generate a dark ambient pad using FFmpeg
    try:
        _run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "120",
            "-af", (
                "sine=f=40:d=120,"  # 40Hz bass drone
                "aecho=0.5:0.6:120:0.15,"  # reverb
                "volume=0.15"  # quiet background
            ),
            "-q:a", "5",
            str(music_path),
        ], timeout=60)
        return music_path if music_path.exists() else None
    except Exception:
        return None


def _mix_voice_with_music(voice_path: Path, output_path: Path, bg_music_path: Optional[Path] = None) -> Path:
    """Mix voice narration with background music."""
    if not bg_music_path or not bg_music_path.exists():
        # No music, just copy voice
        import shutil
        shutil.copy(voice_path, output_path)
        return output_path
    
    # Mix: voice at 1.0, music at 0.3 (background)
    result = _run([
        "ffmpeg", "-y",
        "-i", str(voice_path),
        "-i", str(bg_music_path),
        "-filter_complex", (
            "[0:a]volume=1.0[v];"
            "[1:a]volume=0.25,aloop=loop=-1:size=2147483647[m];"
            "[v][m]amix=inputs=2:duration=first[out]"
        ),
        "-map", "[out]",
        "-c:a", "aac", "-b:a", "128k",
        str(output_path),
    ], timeout=120)
    
    if result.returncode != 0:
        # Fallback: just use voice
        import shutil
        shutil.copy(voice_path, output_path)
    
    return output_path


# ─── Step 3: Child horror voice ───────────────────────────────────────────────

def _generate_possessed_voice(text: str, out_path: Path):
    """edge-tts child voice (AnaNeural) + eerie reverb/breathiness FX."""
    import asyncio

    raw_mp3 = out_path.with_suffix(".raw.mp3")

    async def _synth():
        import edge_tts
        communicate = edge_tts.Communicate(
            text=text,
            voice="en-US-ChristopherNeural",
            rate="+5%",     # slightly faster to keep video under 60s
            pitch="-8Hz",   # push pitch lower for extra depth
        )
        await communicate.save(str(raw_mp3))

    try:
        asyncio.run(_synth())
    except Exception:
        # fallback to gTTS
        tts = gTTS(text=text, lang="en", slow=False)
        tts.save(str(raw_mp3))

    # Deep male horror narrator FX:
    # 1. aecho: ghostly cave-like reverb
    # 2. lowpass: keep the warmth, remove harsh highs
    # 3. bass boost via equalizer
    # 4. volume bump
    audio_filter = (
        "aecho=0.5:0.6:80:0.25,"
        "lowpass=f=8000,"
        "equalizer=f=120:t=o:width=200:g=3,"
        "volume=1.4"
    )
    result = _run([
        "ffmpeg", "-y", "-i", str(raw_mp3),
        "-af", audio_filter,
        "-ar", "44100",
        str(out_path),
    ], timeout=60)
    raw_mp3.unlink(missing_ok=True)
    if not out_path.exists() or out_path.stat().st_size < 1000:
        # fallback: raw edge-tts output
        tts2 = gTTS(text=text, lang="en", slow=False, tld="com.au")
        tts2.save(str(out_path))


# ─── Step 4: Compose each scene video ─────────────────────────────────────────

def _split_caption(text: str, max_chars: int = 22) -> list:
    """Split caption into ≤2 lines of max_chars each. Returns list[str].
    At fontsize=40 on a 720px-wide canvas, ~22 chars per line keeps text
    within safe margins (22 * ~26px ≈ 572px, leaving 74px padding each side).
    """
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

    # Build one drawtext per line, stacked from the bottom.
    # fontsize=40 → each char ≈25px wide → 22 chars ≈ 550px, fits 720px safely.
    # x is clamped so text never bleeds past 30px from either edge.
    font_size = 40
    line_h    = font_size + 10
    dt_common = (
        f"fontsize={font_size}:fontcolor=white@0.96:"
        f"borderw=3:bordercolor=0x000000DD:"
        f"shadowx=2:shadowy=2:shadowcolor=0x8B0000CC:"
        f"x=(w-text_w)/2"
    )
    drawtext_filters = []
    for li, line in enumerate(reversed(cap_lines)):   # bottom-up
        y_pos = 80 + li * line_h
        drawtext_filters.append(
            f"drawtext=text='{line}':{dt_common}:y=h-{y_pos}"
        )

    # Horror color grade: atmospheric but VISIBLE — not too dark
    vf_parts = [
        "scale=720:1280:force_original_aspect_ratio=increase",
        "crop=720:1280",
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s=720x1280",
        "fps=25",
        "eq=contrast=1.1:brightness=0.04:saturation=0.72:gamma_r=1.04:gamma_b=0.95",
        "vignette=PI/5",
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

        # ── 2a. Prepare background music ────────────────────────────────────
        upd(message="Preparing background music…", progress=16)
        bg_music = _get_or_cache_bg_music(job_dir)
        if bg_music:
            upd(message="Background music ready (dark ambient).", progress=16)
        
        # ── 2b. Images sequentially (Pollinations rate-limit friendly) ────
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

        # ── 3. Possessed voice per scene (with background music mix) ────────
        upd(status="voice", message="Generating voice with background music…", progress=46)
        audio_paths: List[Path] = []
        for i, scene in enumerate(scenes):
            voice_path = job_dir / f"scene_{i}_voice.mp3"
            upd(
                message=f"Voice + music: scene {i+1}/{len(scenes)}…",
                progress=46 + int(i / len(scenes) * 18),
            )
            _generate_possessed_voice(scene["scene_text"], voice_path)
            
            # Mix voice with background music
            mixed_path = job_dir / f"scene_{i}_mixed.mp3"
            _mix_voice_with_music(voice_path, mixed_path, bg_music)
            audio_paths.append(mixed_path)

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
