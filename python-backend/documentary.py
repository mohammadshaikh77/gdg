"""
AI Documentary Generator — Pexels/Pixabay + FFmpeg video assembly.

Pipeline:
  1. Script   — Wikipedia → 8 structured scenes
  2. Visuals  — Pexels → Pixabay → Internet Archive → Wikimedia → placeholder
  3. Voiceover— edge-tts per-scene (gives us exact durations)
  4. SFX      — Freesound (optional, needs FREESOUND_API_KEY)
  5. Video    — FFmpeg: Ken Burns per scene → concat → mix audio → portrait MP4
  6. ZIP      — all assets bundled
"""

import asyncio
import json
import os
import re
import subprocess
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

WORK_DIR = Path("/tmp/clipforge_docs")
WORK_DIR.mkdir(parents=True, exist_ok=True)

TONE_VOICES = {
    "Dark and Cinematic": "en-US-GuyNeural",
    "Educational":        "en-US-JennyNeural",
    "Storytelling":       "en-US-EricNeural",
}

STYLE_INTROS = {
    "Documentary":    "In one of history's most dramatic chapters",
    "True Crime":     "What really happened has never been fully told — until now",
    "History Mystery":"Buried beneath official records lies a story the world forgot",
}

SOUND_KEYWORD_MAP = [
    (["explosion","bomb","blast","nuclear","fire"],       "explosion boom"),
    (["ocean","sea","ship","titanic","water","flood"],    "ocean waves crashing"),
    (["crowd","protest","riot","march","people"],         "crowd noise"),
    (["space","rocket","moon","nasa","apollo"],           "rocket launch"),
    (["war","battle","soldier","army","military"],        "war battle sounds"),
    (["storm","hurricane","tornado","weather"],           "thunder storm"),
    (["plane","aircraft","flight","crash"],               "airplane engine"),
    (["hospital","medical","doctor","virus","disease"],   "hospital ambience"),
    (["forest","jungle","nature","animal"],               "forest nature sounds"),
    (["city","urban","traffic","street"],                 "city traffic ambience"),
    (["secret","whisper","hidden","spy"],                 "suspenseful music sting"),
]

VISUAL_KEYWORD_MAP = [
    (["nuclear","chernobyl","reactor","radiation"],       "nuclear reactor disaster"),
    (["titanic","ocean liner","sinking"],                 "ocean ship historical"),
    (["war","battle","military","army","soldier"],        "historical war battlefield"),
    (["space","nasa","moon","rocket","apollo"],           "nasa space mission astronaut"),
    (["berlin","wall","germany","cold war"],              "berlin wall historical"),
    (["kennedy","assassination","president"],             "presidential historical"),
    (["volcano","eruption","lava","pompeii"],             "volcanic eruption"),
    (["plague","disease","pandemic","virus"],             "historical epidemic"),
    (["pyramid","egypt","ancient","pharaoh"],             "ancient egypt pyramid"),
    (["gold","rush","mining","california"],               "gold rush historical"),
    (["crash","stock","economy","financial"],             "financial crisis stock market"),
    (["climate","global warming","ice","glacier"],        "climate change glacier melting"),
]

PLACEHOLDER_COLORS = [
    "#1a0533","#0a1628","#1a2810","#281010",
    "#102028","#281828","#102810","#201028",
]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _pick_sound(text: str) -> str:
    tl = text.lower()
    for keywords, effect in SOUND_KEYWORD_MAP:
        if any(k in tl for k in keywords):
            return effect
    return "dramatic cinematic music sting"


def _pick_visual(text: str, topic: str) -> str:
    combined = (text + " " + topic).lower()
    for keywords, visual in VISUAL_KEYWORD_MAP:
        if any(k in combined for k in keywords):
            return visual
    return topic + " historical documentary"


# ─────────────────────────────────────────────────────────────────────────────
# Step 1 — Script via Wikipedia
# ─────────────────────────────────────────────────────────────────────────────

def _split_into_scenes(paragraphs: List[str], topic: str, tone: str, style: str) -> List[Dict]:
    paras = [p.strip() for p in paragraphs if len(p.strip()) > 80]
    style_intro = STYLE_INTROS.get(style, "The story begins")
    scenes = []

    hook_text = (
        f"{style_intro}. {topic}. "
        + ("What you are about to hear will change how you understand this moment in history."
           if tone == "Dark and Cinematic" else "Here is everything you need to know.")
    )
    scenes.append({
        "scene_number": 1, "title": f"The Story of {topic}",
        "narration": hook_text,
        "visual_description": _pick_visual(topic, topic),
        "sound_effect": _pick_sound(topic), "duration_seconds": 12,
    })

    used = (paras + [""] * 6)[:6]
    for i, para in enumerate(used):
        narration = para[:400].rstrip() if para else f"The events surrounding {topic} continued to unfold in ways few could have predicted."
        for punct in (".", "!", "?"):
            last = narration.rfind(punct)
            if last > 150:
                narration = narration[:last + 1]
                break
        scenes.append({
            "scene_number": i + 2, "title": f"Chapter {i + 2}",
            "narration": narration,
            "visual_description": _pick_visual(narration, topic),
            "sound_effect": _pick_sound(narration),
            "duration_seconds": max(10, min(20, len(narration.split()) // 3)),
        })

    outro = (
        f"The legacy of {topic} lives on to this day. "
        + ("It stands as a reminder of what happens when the unthinkable becomes real. "
           if tone == "Dark and Cinematic" else "Its lessons continue to shape our world. ")
        + ("This is a story that must never be forgotten."
           if style == "History Mystery" else "History remembers.")
    )
    scenes.append({
        "scene_number": 8, "title": "Legacy",
        "narration": outro,
        "visual_description": _pick_visual(topic, topic),
        "sound_effect": "emotional cinematic strings",
        "duration_seconds": 14,
    })
    return scenes[:8]


def fetch_wikipedia_script(topic: str, tone: str, style: str) -> List[Dict]:
    encoded = urllib.parse.quote(topic.replace(" ", "_"))
    summary_paragraphs: List[str] = []
    full_paragraphs: List[str] = []

    with httpx.Client(timeout=15) as client:
        try:
            r = client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}",
                headers={"User-Agent": "ClipForge/1.0"},
            )
            if r.status_code == 200:
                summary_paragraphs.append(r.json().get("extract", ""))
        except Exception:
            pass

        try:
            r2 = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "titles": topic, "prop": "extracts",
                    "explaintext": "1", "exsectionformat": "plain",
                    "format": "json", "redirects": "1",
                },
                headers={"User-Agent": "ClipForge/1.0"},
            )
            if r2.status_code == 200:
                pages = r2.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    extract = page.get("extract", "")
                    if extract:
                        for p in re.split(r"\n+", extract):
                            p = p.strip()
                            if len(p) < 40:
                                continue
                            if "." not in p and len(p) < 80:
                                continue
                            full_paragraphs.append(p)
        except Exception:
            pass

    all_paras = full_paragraphs if len(full_paragraphs) >= 3 else (full_paragraphs + summary_paragraphs)
    if not all_paras:
        all_paras = [f"The history of {topic} is one of the most compelling stories ever told."]

    return _split_into_scenes(all_paras, topic, tone, style)


# ─────────────────────────────────────────────────────────────────────────────
# Step 2 — Visuals: Pexels → Pixabay → Archive → Wikimedia → placeholder
# ─────────────────────────────────────────────────────────────────────────────

def _make_placeholder(scene_num: int, title: str, out_path: Path) -> Path:
    try:
        from PIL import Image, ImageDraw
        color = PLACEHOLDER_COLORS[(scene_num - 1) % len(PLACEHOLDER_COLORS)]
        img = Image.new("RGB", (1920, 1080), color)
        draw = ImageDraw.Draw(img)
        draw.text((960, 490), f"Scene {scene_num}", fill="#ffffff", anchor="mm")
        draw.text((960, 560), title[:40], fill="#9ca3af", anchor="mm")
        img.save(str(out_path), "JPEG", quality=85)
    except Exception:
        out_path.write_bytes(b"")
    return out_path


def fetch_visuals(scenes: List[Dict], job_dir: Path, update_cb, topic: str = "") -> List[Path]:
    pexels_key  = os.environ.get("PEXELS_API_KEY", "")
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "")
    paths: List[Path] = []

    if not topic:
        topic = scenes[0].get("visual_description", "documentary") if scenes else "documentary"

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for scene in scenes:
            n   = scene["scene_number"]
            q   = _scene_search_query(scene, topic)
            out = job_dir / f"scene_{n}_footage.jpg"
            fetched = False

            update_cb(f"Fetching image for scene {n}/8…", 22 + n * 3)

            # ── Pexels ────────────────────────────────────────────────────
            if not fetched and pexels_key:
                try:
                    r = client.get(
                        "https://api.pexels.com/v1/search",
                        params={"query": q, "per_page": 10, "orientation": "landscape"},
                        headers={"Authorization": pexels_key},
                    )
                    photos = r.json().get("photos", [])
                    if not photos:
                        r2 = client.get(
                            "https://api.pexels.com/v1/search",
                            params={"query": q, "per_page": 10},
                            headers={"Authorization": pexels_key},
                        )
                        photos = r2.json().get("photos", [])
                    if photos:
                        # Pick a different photo per scene, never always index 0
                        idx = (n - 1) % len(photos)
                        src = photos[idx]["src"]
                        img_url = src.get("large2x") or src.get("large") or src.get("original")
                        img_r = client.get(img_url)
                        if img_r.status_code == 200 and len(img_r.content) > 2000:
                            out.write_bytes(img_r.content)
                            fetched = True
                            print(f"[Pexels] scene {n}: {q} (idx {idx})")
                except Exception as e:
                    print(f"[Pexels] scene {n}: {e}")

            # ── Pixabay ───────────────────────────────────────────────────
            if not fetched and pixabay_key:
                try:
                    r = client.get(
                        "https://pixabay.com/api/",
                        params={"key": pixabay_key, "q": q,
                                "image_type": "photo", "per_page": 10,
                                "min_width": 800},
                    )
                    hits = r.json().get("hits", [])
                    if hits:
                        idx = (n - 1) % len(hits)
                        img_url = hits[idx].get("largeImageURL") or hits[idx].get("webformatURL", "")
                        if img_url:
                            img_r = client.get(img_url)
                            if img_r.status_code == 200 and len(img_r.content) > 2000:
                                out.write_bytes(img_r.content)
                                fetched = True
                                print(f"[Pixabay] scene {n}: {q}")
                except Exception as e:
                    print(f"[Pixabay] scene {n}: {e}")

            # ── Wikimedia Commons ─────────────────────────────────────────
            if not fetched:
                try:
                    r = client.get(
                        "https://commons.wikimedia.org/w/api.php",
                        params={"action": "query", "generator": "search",
                                "gsrnamespace": "6", "gsrsearch": q, "gsrlimit": "5",
                                "prop": "imageinfo", "iiprop": "url", "iiurlwidth": "900",
                                "format": "json"},
                    )
                    pages = list(r.json().get("query", {}).get("pages", {}).values())
                    # Pick the nth page to diversify
                    idx = (n - 1) % len(pages) if pages else 0
                    for page in pages[idx:idx+1] + pages[:idx]:
                        ii = page.get("imageinfo", [{}])[0]
                        img_url = ii.get("thumburl") or ii.get("url", "")
                        if img_url and img_url.lower().endswith((".jpg", ".jpeg", ".png")):
                            img_r = client.get(img_url)
                            if img_r.status_code == 200 and len(img_r.content) > 1000:
                                out.write_bytes(img_r.content)
                                fetched = True
                                break
                except Exception as e:
                    print(f"[Wikimedia] scene {n}: {e}")

            # ── Pollinations.ai — FREE AI image generation ────────────────
            # Used whenever we don't have a good photo, guaranteed unique per scene
            if not fetched or not out.exists() or out.stat().st_size < 5000:
                try:
                    ai_q = f"{q} cinematic dramatic high quality photorealistic"
                    encoded = urllib.parse.quote(ai_q)
                    seed    = n * 17 + 42
                    r = client.get(
                        f"https://image.pollinations.ai/prompt/{encoded}",
                        params={"width": "576", "height": "1024",
                                "nologo": "true", "seed": str(seed), "model": "flux"},
                        timeout=60,
                    )
                    if r.status_code == 200 and len(r.content) > 5000:
                        out.write_bytes(r.content)
                        fetched = True
                        print(f"[Pollinations] scene {n}: AI image generated")
                except Exception as e:
                    print(f"[Pollinations] scene {n}: {e}")

            # ── Placeholder (last resort) ─────────────────────────────────
            if not fetched or not out.exists() or out.stat().st_size < 100:
                _make_placeholder(n, scene["title"], out)
                print(f"[Placeholder] scene {n}: using coloured placeholder")

            paths.append(out)

    return paths


# ─────────────────────────────────────────────────────────────────────────────
# Step 3 — Per-scene voiceover (edge-tts) → returns durations
# ─────────────────────────────────────────────────────────────────────────────

async def _tts_one(narration: str, voice: str, out_path: Path):
    import edge_tts
    comm = edge_tts.Communicate(narration, voice)
    await comm.save(str(out_path))


def generate_per_scene_voiceovers(
    scenes: List[Dict], tone: str, job_dir: Path, update_cb
) -> Dict[int, Path]:
    """Generate one MP3 per scene; returns {scene_number: Path}."""
    voice = TONE_VOICES.get(tone, "en-US-GuyNeural")
    audios: Dict[int, Path] = {}
    for scene in scenes:
        n   = scene["scene_number"]
        out = job_dir / f"scene_{n}_voice.mp3"
        asyncio.run(_tts_one(scene["narration"], voice, out))
        audios[n] = out
        update_cb(f"Voiceover for scene {n}/8…", 56 + n * 2)
    # Also save combined voiceover.mp3 for preview player
    combined = job_dir / "voiceover.mp3"
    full_script = "\n\n".join(s["narration"] for s in scenes)
    asyncio.run(_tts_one(full_script, voice, combined))
    return audios


def _audio_duration(path: Path) -> float:
    """Use ffprobe to get exact audio duration in seconds."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", str(path)],
            capture_output=True, text=True, timeout=15,
        )
        data = json.loads(result.stdout)
        for stream in data.get("streams", []):
            if "duration" in stream:
                return float(stream["duration"])
    except Exception:
        pass
    return 10.0


# ─────────────────────────────────────────────────────────────────────────────
# Step 4 — Sound effects (Freesound, optional)
# ─────────────────────────────────────────────────────────────────────────────

def fetch_sound_effects(scenes: List[Dict], job_dir: Path, update_cb) -> Dict[int, Path]:
    key = os.environ.get("FREESOUND_API_KEY", "")
    results: Dict[int, Path] = {}
    if not key:
        update_cb("Skipping sound effects (no FREESOUND_API_KEY)…", 54)
        return results
    with httpx.Client(timeout=12, follow_redirects=True) as client:
        for scene in scenes:
            n = scene["scene_number"]
            try:
                r = client.get(
                    "https://freesound.org/apiv2/search/text/",
                    params={"query": scene.get("sound_effect","cinematic music"),
                            "token": key, "fields": "id,name,previews",
                            "filter": "duration:[1 TO 30]", "page_size": 1},
                )
                hits = r.json().get("results", [])
                if hits:
                    url = hits[0]["previews"].get("preview-hq-mp3", "")
                    if url:
                        audio = client.get(url)
                        if audio.status_code == 200:
                            p = job_dir / f"scene_{n}_sfx.mp3"
                            p.write_bytes(audio.content)
                            results[n] = p
            except Exception:
                pass
    return results


# ─────────────────────────────────────────────────────────────────────────────
# Step 5 — FFmpeg video assembly (fully produced)
# ─────────────────────────────────────────────────────────────────────────────

MUSIC_DIR = Path(__file__).parent / "music"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/run/current-system/sw/share/X11/fonts/DejaVuSans-Bold.ttf",
    "/nix/store/*/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _find_font() -> Optional[str]:
    import glob as _glob
    for pattern in FONT_CANDIDATES:
        if "*" in pattern:
            matches = _glob.glob(pattern)
            if matches:
                return matches[0]
        elif Path(pattern).exists():
            return pattern
    try:
        r = subprocess.run(
            ["fc-list", "--format=%{file}\n"],
            capture_output=True, text=True, timeout=8,
        )
        for line in r.stdout.splitlines():
            line = line.strip()
            if line and ("Bold" in line or "bold" in line) and Path(line).exists():
                return line
        for line in r.stdout.splitlines():
            line = line.strip()
            if line and Path(line).exists():
                return line
    except Exception:
        pass
    return None


def _esc(text: str) -> str:
    return re.sub(r"[\\:'\"<>&]", " ", text).strip()


def _make_title_card(topic: str, job_dir: Path, font_path: Optional[str], duration: float = 4.5) -> Optional[Path]:
    out = job_dir / "title_card.mp4"
    title_esc = _esc(topic[:48])
    sub_esc   = "A ClipForge Documentary"

    if font_path:
        vf = (
            f"drawtext=text='{title_esc}':fontfile='{font_path}':fontsize=74"
            f":fontcolor=white@0.95:x=(w-text_w)/2:y=(h-text_h)/2-50"
            f":shadowcolor=black@0.9:shadowx=3:shadowy=3:enable='gte(t,0.6)',"
            f"drawtext=text='{sub_esc}':fontfile='{font_path}':fontsize=38"
            f":fontcolor=#a855f7@0.9:x=(w-text_w)/2:y=(h+text_h)/2+80"
            f":shadowcolor=black@0.7:shadowx=2:shadowy=2:enable='gte(t,1.4)',"
            "format=yuv420p"
        )
    else:
        vf = "format=yuv420p"

    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=0x0a0a0f:s=1920x1080:d={duration}:r=24",
        "-f", "lavfi", "-i", f"anullsrc=cl=stereo:r=44100",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-c:a", "aac", "-b:a", "64k",
        "-t", str(duration),
        str(out),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=60)
        return out if out.exists() and out.stat().st_size > 1000 else None
    except Exception as e:
        print(f"[FFmpeg] title card error: {e}")
        return None


def _make_outro_card(job_dir: Path, font_path: Optional[str], duration: float = 3.0) -> Optional[Path]:
    out = job_dir / "outro_card.mp4"
    if font_path:
        vf = (
            f"drawtext=text='Created by ClipForge':fontfile='{font_path}':fontsize=52"
            f":fontcolor=white@0.9:x=(w-text_w)/2:y=(h-text_h)/2"
            f":shadowcolor=black@0.7:shadowx=2:shadowy=2:enable='gte(t,0.3)',"
            "format=yuv420p"
        )
    else:
        vf = "format=yuv420p"
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=0x0a0a0f:s=1920x1080:d={duration}:r=24",
        "-f", "lavfi", "-i", f"anullsrc=cl=stereo:r=44100",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-c:a", "aac", "-b:a", "64k",
        "-t", str(duration),
        str(out),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=60)
        return out if out.exists() and out.stat().st_size > 1000 else None
    except Exception as e:
        print(f"[FFmpeg] outro card error: {e}")
        return None


def _build_caption_vf(narration: str, duration: float, font_path: str) -> List[str]:
    """Build drawtext filter list for rolling word-group captions."""
    words = narration.split()
    if not words or duration < 2.0:
        return []
    chunk_size = 5
    chunks = [" ".join(words[i:i+chunk_size]) for i in range(0, len(words), chunk_size)]
    usable   = max(1.0, duration - 1.2)
    time_per = usable / len(chunks)
    parts: List[str] = []
    for i, chunk in enumerate(chunks):
        t0 = 0.5 + i * time_per
        t1 = min(t0 + time_per + 0.1, duration - 0.3)
        esc = _esc(chunk)
        if not esc:
            continue
        parts.append(
            f"drawtext=text='{esc}':fontfile='{font_path}':fontsize=48"
            f":fontcolor=white@0.97:box=1:boxcolor=black@0.5:boxborderw=12"
            f":x=(w-text_w)/2:y=h*0.77"
            f":shadowcolor=black@0.85:shadowx=2:shadowy=2"
            f":enable='between(t,{t0:.2f},{t1:.2f})'"
        )
    return parts


def _scene_search_query(scene: Dict, topic: str) -> str:
    """Build a unique, narration-derived search query for each scene.

    Bypasses _pick_visual so every scene gets its own specific keywords
    instead of the same generic category label.
    """
    STOP = {
        "the","a","an","and","or","but","in","on","at","to","for","of","with",
        "by","from","as","is","was","are","were","be","been","being","have",
        "has","had","it","its","this","that","these","those","will","would",
        "could","should","their","they","also","more","when","which","what",
        "during","after","before","since","while","about","around","into",
        "over","under","such","very","just","only","then","than","here","there",
    }
    narration = scene.get("narration", "")
    title     = scene.get("title", "")
    n         = scene["scene_number"]

    raw_words = (narration + " " + title).split()
    content_words = [
        w.strip(".,;:!?'\"()-")
        for w in raw_words
        if len(w.strip(".,;:!?'\"()-")) > 4
        and w.strip(".,;:!?'\"()-").isalpha()
        and w.strip(".,;:!?'\"()-").lower() not in STOP
    ]

    if not content_words:
        return topic

    total = len(content_words)
    idx   = ((n - 1) * 3) % total
    selected: list = []
    for offset in range(total):
        w = content_words[(idx + offset) % total]
        if w not in selected:
            selected.append(w)
        if len(selected) == 3:
            break

    return " ".join(selected)


def _make_scene_clip(
    image_path: Path,
    audio_path: Path,
    out_path: Path,
    duration: float,
    scene_title: str,
    scene_num: int,
    total_scenes: int,
    font_path: Optional[str],
    sfx_path: Optional[Path] = None,
    narration: str = "",
) -> bool:
    """Ken Burns zoom + landscape crop + title + rolling captions + optional SFX mix."""
    fps    = 24
    frames = max(int(duration * fps) + fps, fps * 2)
    safe_title = _esc(scene_title[:38])

    vf_parts = [
        "scale=1920:1080:force_original_aspect_ratio=increase",
        "crop=1920:1080",
        f"zoompan=z='min(zoom+0.0004,1.05)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:fps={fps}:s=1920x1080",
        "vignette=PI/5",
    ]
    if font_path:
        # Scene title — top of frame
        if safe_title:
            vf_parts.append(
                f"drawtext=text='{safe_title}':fontfile='{font_path}':fontsize=46"
                f":fontcolor=white@0.92:box=1:boxcolor=black@0.5:boxborderw=10"
                f":x=(w-text_w)/2:y=64"
                f":shadowcolor=black@0.8:shadowx=2:shadowy=2"
                f":enable='between(t,0.3,{min(duration-0.3,3.5):.1f})'"
            )
        # Scene counter — top right
        vf_parts.append(
            f"drawtext=text='{scene_num} / {total_scenes}':fontfile='{font_path}':fontsize=30"
            f":fontcolor=white@0.6:x=w-text_w-28:y=44"
            f":enable='gte(t,0.3)'"
        )
        # Rolling word captions — bottom centre
        if narration:
            vf_parts.extend(_build_caption_vf(narration, duration, font_path))
    vf_parts.append("format=yuv420p")
    vf = ",".join(vf_parts)

    has_sfx = sfx_path and sfx_path.exists() and sfx_path.stat().st_size > 1000

    # Always normalize voiceover to clean stereo — edge-tts MP3 can decode
    # as unexpected channel counts (27ch) which breaks FFmpeg concat audio.
    AUDIO_NORM = "aresample=44100,aformat=channel_layouts=stereo"

    if has_sfx:
        fade_start = max(0.0, duration - 1.5)
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", str(image_path),
            "-i", str(audio_path),
            "-i", str(sfx_path),
            "-filter_complex",
            f"[0:v]{vf}[v];"
            f"[1:a]{AUDIO_NORM}[vo];"
            f"[2:a]volume=0.12,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_start:.1f}:d=1.5,"
            f"{AUDIO_NORM}[sfx];"
            f"[vo][sfx]amix=inputs=2:duration=first:dropout_transition=2[outa]",
            "-map", "[v]", "-map", "[outa]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-c:a", "aac", "-b:a", "128k",
            "-t", str(duration + 0.2),
            str(out_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", str(image_path),
            "-i", str(audio_path),
            "-filter_complex",
            f"[0:v]{vf}[v];"
            f"[1:a]{AUDIO_NORM}[outa]",
            "-map", "[v]", "-map", "[outa]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-c:a", "aac", "-b:a", "128k",
            "-t", str(duration + 0.2),
            "-shortest",
            str(out_path),
        ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=240)
        ok = out_path.exists() and out_path.stat().st_size > 1000
        if not ok:
            print(f"[FFmpeg] scene {scene_num} stderr: {result.stderr[-1500:]}")
        return ok
    except Exception as e:
        print(f"[FFmpeg] scene clip error: {e}")
        return False


def assemble_video(
    scenes: List[Dict],
    visual_paths: List[Path],
    scene_audios: Dict[int, Path],
    sfx_paths: Dict[int, Path],
    job_dir: Path,
    topic: str,
    job_id: str,
    update_cb,
) -> Optional[Path]:
    """Assemble all scene clips into a fully produced portrait documentary MP4."""
    font_path  = _find_font()
    total      = len(scenes)
    clip_paths: List[Path] = []

    # ── Intro title card ──────────────────────────────────────────────────────
    update_cb("Creating intro title card…", 77)
    title_card = _make_title_card(topic, job_dir, font_path, duration=4.5)
    if title_card:
        clip_paths.append(title_card)

    # ── Scene clips ───────────────────────────────────────────────────────────
    for i, scene in enumerate(scenes):
        n          = scene["scene_number"]
        img_path   = visual_paths[i] if i < len(visual_paths) else None
        audio_path = scene_audios.get(n)
        sfx_path   = sfx_paths.get(n)
        clip_out   = job_dir / f"scene_{n}_clip.mp4"

        if not img_path or not img_path.exists() or img_path.stat().st_size < 100:
            _make_placeholder(n, scene["title"], job_dir / f"scene_{n}_footage.jpg")
            img_path = job_dir / f"scene_{n}_footage.jpg"

        if not audio_path or not audio_path.exists():
            update_cb(f"Skipping scene {n} (no audio)…", 78 + i)
            continue

        duration = _audio_duration(audio_path)
        pct = 78 + int((i / total) * 14)
        update_cb(f"Rendering scene {n}/{total} ({duration:.1f}s)…", pct)

        ok = _make_scene_clip(
            img_path, audio_path, clip_out, duration,
            scene["title"], n, total, font_path, sfx_path,
            narration=scene.get("narration", ""),
        )
        if ok:
            clip_paths.append(clip_out)
        else:
            print(f"[ClipForge] scene {n} render failed, skipping")

    # ── Outro card ────────────────────────────────────────────────────────────
    outro = _make_outro_card(job_dir, font_path, duration=3.0)
    if outro:
        clip_paths.append(outro)

    if not clip_paths:
        return None

    # ── Concat all clips ──────────────────────────────────────────────────────
    update_cb("Concatenating all scenes…", 93)
    concat_txt = job_dir / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.name}'" for p in clip_paths),
        encoding="utf-8",
    )

    slug       = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:30]
    final_path = job_dir / f"documentary_{slug}_{job_id}.mp4"

    # ── Background music detection ────────────────────────────────────────────
    music_file: Optional[Path] = None
    if MUSIC_DIR.exists():
        for ext in ("*.mp3", "*.m4a", "*.aac", "*.wav", "*.ogg"):
            candidates = list(MUSIC_DIR.glob(ext))
            if candidates:
                music_file = candidates[0]
                break

    if music_file and music_file.exists() and music_file.stat().st_size > 1000:
        # Step 1: concat (copy streams — clips share same codec)
        update_cb("Mixing background music…", 95)
        raw_concat = job_dir / "raw_concat.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
             "-i", str(concat_txt), "-c", "copy", str(raw_concat)],
            capture_output=True, timeout=300, cwd=str(job_dir),
        )
        if raw_concat.exists() and raw_concat.stat().st_size > 10000:
            total_dur = _audio_duration(raw_concat)
            fade_out  = max(0.0, total_dur - 3.0)
            cmd_mix = [
                "ffmpeg", "-y",
                "-i", str(raw_concat),
                "-stream_loop", "-1", "-i", str(music_file),
                "-filter_complex",
                f"[1:a]volume=0.08,afade=t=in:st=0:d=2,afade=t=out:st={fade_out:.1f}:d=3[music];"
                f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=3[outa]",
                "-map", "0:v", "-map", "[outa]",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart",
                str(final_path),
            ]
            try:
                result = subprocess.run(cmd_mix, capture_output=True, timeout=400)
                if final_path.exists() and final_path.stat().st_size > 10000:
                    return final_path
                print(f"[FFmpeg music mix stderr]: {result.stderr[-2000:]}")
            except Exception as e:
                print(f"[FFmpeg music mix error]: {e}")
        # Fallback: use raw concat as final
        if raw_concat.exists() and raw_concat.stat().st_size > 10000:
            raw_concat.rename(final_path)
            return final_path if final_path.exists() else None
    else:
        # No music — direct concat with re-encode for consistent streams
        update_cb("Finalizing video…", 95)
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(final_path),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, timeout=300,
                                    cwd=str(job_dir))
            if final_path.exists() and final_path.stat().st_size > 10000:
                return final_path
            print(f"[FFmpeg concat stderr]: {result.stderr[-2000:]}")
        except Exception as e:
            print(f"[FFmpeg concat error]: {e}")
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Step 6 — ZIP
# ─────────────────────────────────────────────────────────────────────────────

def package_zip(
    topic: str, job_id: str,
    scenes: List[Dict],
    visual_paths: List[Path],
    sfx_paths: Dict[int, Path],
    voiceover: Path,
    video_path: Optional[Path],
    job_dir: Path,
) -> Path:
    script_lines = [
        f"[Scene {s['scene_number']}] {s['title']} ({s['duration_seconds']}s)\n{s['narration']}\n"
        for s in scenes
    ]
    script_txt = job_dir / "script.txt"
    script_txt.write_text("\n".join(script_lines), encoding="utf-8")

    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:40]
    title_meta = f"{topic}: The Untold Story | Mini Documentary"
    desc_meta  = (
        f"The full story of {topic} — assembled by ClipForge AI.\n\n"
        f"#shorts #{slug} #documentary #history #facts"
    )
    hashtags   = f"#{slug} #documentary #history #facts #shorts #viral #storytelling"
    meta_txt   = job_dir / "metadata.txt"
    meta_txt.write_text(
        f"TITLE:\n{title_meta}\n\nDESCRIPTION:\n{desc_meta}\n\nHASHTAGS:\n{hashtags}\n",
        encoding="utf-8",
    )

    zip_name = f"documentary_{slug}_{job_id}.zip"
    zip_path = job_dir / zip_name
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as zf:
        if video_path and video_path.exists():
            zf.write(str(video_path), video_path.name)
        if voiceover.exists():
            zf.write(str(voiceover), "voiceover.mp3")
        zf.write(str(script_txt),  "script.txt")
        zf.write(str(meta_txt),    "metadata.txt")
        for p in visual_paths:
            if p and p.exists() and p.stat().st_size > 100:
                zf.write(str(p), p.name)
        for n, p in sfx_paths.items():
            if p.exists():
                zf.write(str(p), p.name)
    return zip_path


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator
# ─────────────────────────────────────────────────────────────────────────────

def run_documentary(
    job_id: str, topic: str, tone: str, style: str,
    jobs: Dict[str, Any],
):
    def update(message: str, progress: int, **kw):
        jobs[job_id].update({"message": message, "progress": progress, **kw})

    try:
        job_dir = WORK_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        # 1 — Script
        update("Generating script from Wikipedia…", 8, status="scripting")
        scenes = fetch_wikipedia_script(topic, tone, style)
        (job_dir / "scenes.json").write_text(
            json.dumps(scenes, ensure_ascii=False, indent=2))
        update(f"Script ready — {len(scenes)} scenes", 18)

        # 2 — Visuals
        update("Fetching footage via Pexels & Pixabay…", 20, status="visuals")
        visual_paths = fetch_visuals(scenes, job_dir, update, topic=topic)

        # 3 — Voiceover (per-scene for exact durations)
        update("Generating AI voiceover…", 54, status="voiceover")
        scene_audios = generate_per_scene_voiceovers(scenes, tone, job_dir, update)

        # 4 — SFX (optional)
        update("Fetching sound effects…", 74, status="sfx")
        sfx_paths = fetch_sound_effects(scenes, job_dir, update)

        # 5 — Video assembly
        update("Assembling documentary video…", 76, status="video")
        video_path = assemble_video(
            scenes, visual_paths, scene_audios, sfx_paths,
            job_dir, topic, job_id, update,
        )

        # 6 — ZIP
        update("Packaging ZIP…", 96, status="zipping")
        voiceover = job_dir / "voiceover.mp3"
        zip_path  = package_zip(topic, job_id, scenes, visual_paths,
                                sfx_paths, voiceover, video_path, job_dir)

        # Build scene results for UI
        scene_results = []
        for i, scene in enumerate(scenes):
            vp = visual_paths[i] if i < len(visual_paths) else None
            scene_results.append({
                **scene,
                "image_file": vp.name if vp and vp.exists() and vp.stat().st_size > 100 else None,
                "sfx_file":   sfx_paths[scene["scene_number"]].name
                              if scene["scene_number"] in sfx_paths else None,
            })

        slug       = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:40]
        title_meta = f"{topic}: The Untold Story | Mini Documentary"
        desc_meta  = (
            f"The full story of {topic} — assembled by ClipForge AI.\n\n"
            f"#shorts #{slug} #documentary #history #facts"
        )
        hashtags   = f"#{slug} #documentary #history #facts #shorts #viral #storytelling"

        jobs[job_id].update({
            "status": "done", "progress": 100,
            "message": "Documentary video ready!",
            "scenes": scene_results,
            "voiceover_file": "voiceover.mp3" if voiceover.exists() else None,
            "video_file": video_path.name if video_path and video_path.exists() else None,
            "zip_file": zip_path.name,
            "metadata": {
                "title": title_meta,
                "description": desc_meta,
                "hashtags": hashtags,
            },
        })

    except Exception as e:
        import traceback; traceback.print_exc()
        jobs[job_id].update({
            "status": "error", "progress": 0,
            "message": "Failed", "error": str(e),
        })
