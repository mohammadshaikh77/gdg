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
        img = Image.new("RGB", (1080, 1920), color)
        draw = ImageDraw.Draw(img)
        draw.text((540, 880), f"Scene {scene_num}", fill="#ffffff", anchor="mm")
        draw.text((540, 960), title[:40], fill="#9ca3af", anchor="mm")
        img.save(str(out_path), "JPEG", quality=85)
    except Exception:
        out_path.write_bytes(b"")
    return out_path


def fetch_visuals(scenes: List[Dict], job_dir: Path, update_cb) -> List[Path]:
    pexels_key  = os.environ.get("PEXELS_API_KEY", "")
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "")
    paths: List[Path] = []

    with httpx.Client(timeout=15, follow_redirects=True) as client:
        for scene in scenes:
            n   = scene["scene_number"]
            q   = scene["visual_description"]
            out = job_dir / f"scene_{n}_footage.jpg"
            fetched = False

            # ── Pexels ────────────────────────────────────────────────────
            if not fetched and pexels_key:
                try:
                    r = client.get(
                        "https://api.pexels.com/v1/search",
                        params={"query": q, "per_page": 5, "orientation": "portrait"},
                        headers={"Authorization": pexels_key},
                    )
                    photos = r.json().get("photos", [])
                    if not photos:
                        # Try landscape fallback
                        r2 = client.get(
                            "https://api.pexels.com/v1/search",
                            params={"query": q, "per_page": 5},
                            headers={"Authorization": pexels_key},
                        )
                        photos = r2.json().get("photos", [])
                    if photos:
                        img_url = photos[0]["src"].get("large", photos[0]["src"]["original"])
                        img_r = client.get(img_url)
                        if img_r.status_code == 200 and len(img_r.content) > 2000:
                            out.write_bytes(img_r.content)
                            fetched = True
                except Exception:
                    pass

            # ── Pixabay ───────────────────────────────────────────────────
            if not fetched and pixabay_key:
                try:
                    r = client.get(
                        "https://pixabay.com/api/",
                        params={
                            "key": pixabay_key, "q": q,
                            "image_type": "photo", "per_page": 5,
                            "min_width": 800,
                        },
                    )
                    hits = r.json().get("hits", [])
                    if hits:
                        img_url = hits[0].get("largeImageURL", hits[0].get("webformatURL", ""))
                        if img_url:
                            img_r = client.get(img_url)
                            if img_r.status_code == 200 and len(img_r.content) > 2000:
                                out.write_bytes(img_r.content)
                                fetched = True
                except Exception:
                    pass

            # ── Internet Archive ──────────────────────────────────────────
            if not fetched:
                try:
                    r = client.get(
                        "https://archive.org/advancedsearch.php",
                        params={"q": q, "mediatype": "movies", "output": "json",
                                "rows": "3", "fl[]": "identifier,title"},
                    )
                    docs = r.json().get("response", {}).get("docs", [])
                    if docs:
                        thumb = client.get(f"https://archive.org/services/img/{docs[0]['identifier']}")
                        if thumb.status_code == 200 and len(thumb.content) > 1000:
                            out.write_bytes(thumb.content)
                            fetched = True
                except Exception:
                    pass

            # ── Wikimedia Commons ─────────────────────────────────────────
            if not fetched:
                try:
                    r = client.get(
                        "https://commons.wikimedia.org/w/api.php",
                        params={
                            "action": "query", "generator": "search",
                            "gsrnamespace": "6", "gsrsearch": q, "gsrlimit": "3",
                            "prop": "imageinfo", "iiprop": "url", "iiurlwidth": "800",
                            "format": "json",
                        },
                    )
                    pages = r.json().get("query", {}).get("pages", {})
                    for page in pages.values():
                        ii = page.get("imageinfo", [{}])[0]
                        img_url = ii.get("thumburl") or ii.get("url", "")
                        if img_url and img_url.lower().endswith((".jpg", ".jpeg", ".png")):
                            img_r = client.get(img_url)
                            if img_r.status_code == 200 and len(img_r.content) > 1000:
                                out.write_bytes(img_r.content)
                                fetched = True
                                break
                except Exception:
                    pass

            # ── Placeholder ───────────────────────────────────────────────
            if not fetched or not out.exists() or out.stat().st_size < 100:
                _make_placeholder(n, scene["title"], out)

            paths.append(out)
            update_cb(f"Fetching footage for scene {n}/8 via Pexels/Pixabay…", 22 + n * 3)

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
# Step 5 — FFmpeg video assembly
# ─────────────────────────────────────────────────────────────────────────────

def _make_scene_clip(
    image_path: Path,
    audio_path: Path,
    out_path: Path,
    duration: float,
    scene_title: str,
) -> bool:
    """Ken Burns zoom + portrait crop + audio → scene_N_clip.mp4"""
    fps   = 24
    frames = max(int(duration * fps) + fps, fps * 2)

    # Escape title for drawtext
    safe_title = re.sub(r"[\\:']", "", scene_title)[:30]

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        f"zoompan=z='min(zoom+0.0004,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:fps={fps}:s=1080x1920,"
        "format=yuv420p"
    )

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image_path),
        "-i",           str(audio_path),
        "-filter_complex", f"[0:v]{vf}[v]",
        "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-c:a", "aac", "-b:a", "128k",
        "-t", str(duration + 0.2),
        "-shortest",
        str(out_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=180)
        return out_path.exists() and out_path.stat().st_size > 1000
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
    """Assemble all scene clips into one portrait MP4."""
    total = len(scenes)
    clip_paths: List[Path] = []

    for i, scene in enumerate(scenes):
        n = scene["scene_number"]
        img_path   = visual_paths[i] if i < len(visual_paths) else None
        audio_path = scene_audios.get(n)
        clip_out   = job_dir / f"scene_{n}_clip.mp4"

        if not img_path or not img_path.exists() or img_path.stat().st_size < 100:
            _make_placeholder(n, scene["title"], job_dir / f"scene_{n}_footage.jpg")
            img_path = job_dir / f"scene_{n}_footage.jpg"

        if not audio_path or not audio_path.exists():
            update_cb(f"Skipping scene {n} (no audio)…", 76 + i)
            continue

        duration = _audio_duration(audio_path)
        pct = 76 + int((i / total) * 18)
        update_cb(f"Rendering scene {n}/{total} ({duration:.1f}s)…", pct)

        ok = _make_scene_clip(img_path, audio_path, clip_out, duration, scene["title"])
        if ok:
            clip_paths.append(clip_out)
        else:
            print(f"[ClipForge] scene {n} render failed, skipping")

    if not clip_paths:
        return None

    update_cb("Concatenating scenes…", 94)
    # Write concat list
    concat_txt = job_dir / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.name}'" for p in clip_paths),
        encoding="utf-8",
    )

    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:30]
    final_path = job_dir / f"documentary_{slug}_{job_id}.mp4"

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
        visual_paths = fetch_visuals(scenes, job_dir, update)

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
