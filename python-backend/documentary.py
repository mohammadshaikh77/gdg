"""
AI Documentary Generator — zero paid APIs.

Pipeline:
  1. Script from Wikipedia + template engine (8 scenes)
  2. Visuals from Internet Archive → Wikimedia → placeholder
  3. Sound effects from Freesound (optional, needs FREESOUND_API_KEY)
  4. Voiceover via edge-tts (local, free)
  5. ZIP packaging
"""

import asyncio
import json
import os
import re
import urllib.parse
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

WORK_DIR = Path("/tmp/clipforge_docs")
WORK_DIR.mkdir(parents=True, exist_ok=True)

CAPCUT_INSTRUCTIONS = """HOW TO ASSEMBLE YOUR DOCUMENTARY IN CAPCUT — 10 MINUTES

Open CapCut. Create new project. Select 9:16 ratio.
Import scene_1_footage.jpg through scene_8_footage.jpg IN ORDER.
Set each image duration to match the scene duration in script.txt.
Import voiceover.mp3 as the main audio track.
For each scene add the matching scene_N_sfx.mp3 as a secondary audio track at low volume 20 percent.
Click Auto Captions. Select bold white style. Increase font size to maximum.
On each image click Effects then Basic Zoom for Ken Burns movement.
Go to Audio then Music and add a low-volume cinematic background track.
Export at 1080x1920 resolution 60fps.
Upload directly to YouTube Shorts or TikTok.
"""

TONE_VOICES = {
    "Dark and Cinematic": "en-US-GuyNeural",
    "Educational": "en-US-JennyNeural",
    "Storytelling": "en-US-EricNeural",
}

STYLE_INTROS = {
    "Documentary": "In one of history's most dramatic chapters",
    "True Crime": "What really happened has never been fully told — until now",
    "History Mystery": "Buried beneath official records lies a story the world forgot",
}

# ─────────────────────────────────────────────────────────────────────────────
# Step 1 — Script generation via Wikipedia
# ─────────────────────────────────────────────────────────────────────────────

SOUND_KEYWORD_MAP = [
    (["explosion", "bomb", "blast", "nuclear", "fire"], "explosion boom"),
    (["ocean", "sea", "ship", "titanic", "water", "flood"], "ocean waves crashing"),
    (["crowd", "protest", "riot", "march", "people"], "crowd noise"),
    (["space", "rocket", "moon", "nasa", "apollo"], "rocket launch"),
    (["war", "battle", "soldier", "army", "military"], "war battle sounds"),
    (["storm", "hurricane", "tornado", "weather"], "thunder storm"),
    (["music", "concert", "band", "song"], "concert crowd"),
    (["plane", "aircraft", "flight", "crash"], "airplane engine"),
    (["hospital", "medical", "doctor", "virus", "disease"], "hospital ambience"),
    (["forest", "jungle", "nature", "animal"], "forest nature sounds"),
    (["city", "urban", "traffic", "street"], "city traffic ambience"),
    (["secret", "whisper", "hidden", "spy"], "suspenseful music sting"),
]

VISUAL_KEYWORD_MAP = [
    (["nuclear", "chernobyl", "reactor", "radiation"], "nuclear reactor power plant"),
    (["titanic", "ship", "ocean liner", "sinking"], "ocean ship historical"),
    (["war", "battle", "military", "army", "soldier"], "historical war battlefield"),
    (["space", "nasa", "moon", "rocket", "apollo"], "nasa space mission"),
    (["berlin", "wall", "germany", "cold war"], "berlin wall historical"),
    (["kennedy", "assassination", "president"], "presidential historical footage"),
    (["volcano", "eruption", "lava", "pompeii"], "volcanic eruption nature"),
    (["plague", "disease", "pandemic", "virus"], "historical epidemic"),
    (["pyramid", "egypt", "ancient", "pharaoh"], "ancient egypt pyramid"),
    (["gold", "rush", "mining", "california"], "gold rush historical"),
]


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
    # Fallback: use topic words
    return topic + " historical documentary"


def _split_into_scenes(paragraphs: List[str], topic: str, tone: str, style: str) -> List[Dict]:
    """Turn Wikipedia paragraphs into 8 structured scenes."""
    # Filter empty paragraphs
    paras = [p.strip() for p in paragraphs if len(p.strip()) > 80]

    style_intro = STYLE_INTROS.get(style, "The story begins")
    scenes = []

    # Scene 1 — Hook / intro
    hook_text = (
        f"{style_intro}. {topic}. "
        f"{'What you are about to hear will change how you understand this moment in history.' if tone == 'Dark and Cinematic' else 'Here is everything you need to know.'}"
    )
    scenes.append({
        "scene_number": 1,
        "title": f"The Story of {topic}",
        "narration": hook_text,
        "visual_description": _pick_visual(topic, topic),
        "sound_effect": _pick_sound(topic),
        "duration_seconds": 12,
    })

    # Scenes 2–7 — From Wikipedia paragraphs
    used = paras[:6] if len(paras) >= 6 else (paras + [""] * 6)[:6]
    for i, para in enumerate(used):
        narration = para[:400].rstrip() if para else f"The events surrounding {topic} continued to unfold in ways few could have predicted."
        # Trim to nearest sentence end
        for punct in (".", "!", "?"):
            last = narration.rfind(punct)
            if last > 150:
                narration = narration[:last + 1]
                break
        scenes.append({
            "scene_number": i + 2,
            "title": f"Chapter {i + 2}",
            "narration": narration,
            "visual_description": _pick_visual(narration, topic),
            "sound_effect": _pick_sound(narration),
            "duration_seconds": max(10, min(20, len(narration.split()) // 3)),
        })

    # Scene 8 — Outro / legacy
    outro = (
        f"The legacy of {topic} lives on to this day. "
        f"{'It stands as a reminder of what happens when the unthinkable becomes real.' if tone == 'Dark and Cinematic' else 'Its lessons continue to shape our world.'} "
        f"{'This is a story that must never be forgotten.' if style == 'History Mystery' else 'History remembers.'}"
    )
    scenes.append({
        "scene_number": 8,
        "title": "Legacy",
        "narration": outro,
        "visual_description": _pick_visual(topic, topic),
        "sound_effect": "emotional cinematic strings",
        "duration_seconds": 14,
    })

    return scenes[:8]


def fetch_wikipedia_script(topic: str, tone: str, style: str) -> List[Dict]:
    """Fetch Wikipedia content and build 8 scenes."""
    encoded = urllib.parse.quote(topic.replace(" ", "_"))

    with httpx.Client(timeout=15) as client:
        # Try REST summary first for intro text
        summary_paragraphs: List[str] = []
        try:
            r = client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}",
                headers={"User-Agent": "ClipForge/1.0"},
            )
            if r.status_code == 200:
                data = r.json()
                summary_paragraphs.append(data.get("extract", ""))
        except Exception:
            pass

        # Full article text via extracts API (full article, plain text)
        full_paragraphs: List[str] = []
        try:
            r2 = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "titles": topic,
                    "prop": "extracts",
                    "explaintext": "1",
                    "exsectionformat": "plain",
                    "format": "json",
                    "redirects": "1",
                },
                headers={"User-Agent": "ClipForge/1.0"},
            )
            if r2.status_code == 200:
                pages = r2.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    extract = page.get("extract", "")
                    if extract:
                        # Split on newlines (Wikipedia plaintext uses \n between paragraphs)
                        raw_paras = re.split(r"\n+", extract)
                        for p in raw_paras:
                            p = p.strip()
                            # Skip section headers (short lines / all-caps words)
                            if len(p) < 40:
                                continue
                            # Skip lines that look like section headers (no period)
                            if "." not in p and len(p) < 80:
                                continue
                            full_paragraphs.append(p)
        except Exception:
            pass

        all_paras = full_paragraphs if len(full_paragraphs) >= 3 else (full_paragraphs + summary_paragraphs)
        if not all_paras:
            # Ultimate fallback: generic scenes
            all_paras = [f"The history of {topic} is one of the most compelling stories ever told."]

    return _split_into_scenes(all_paras, topic, tone, style)


# ─────────────────────────────────────────────────────────────────────────────
# Step 2 — Fetch visuals
# ─────────────────────────────────────────────────────────────────────────────

PLACEHOLDER_COLORS = [
    "#1a0533", "#0a1628", "#1a2810", "#281010",
    "#102028", "#281828", "#102810", "#201028",
]


def _make_placeholder(scene_num: int, title: str, out_path: Path) -> Path:
    """Generate a simple colored placeholder PNG using Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        color = PLACEHOLDER_COLORS[(scene_num - 1) % len(PLACEHOLDER_COLORS)]
        img = Image.new("RGB", (1080, 1920), color)
        draw = ImageDraw.Draw(img)
        # Draw scene number
        draw.text((540, 880), f"Scene {scene_num}", fill="#ffffff", anchor="mm")
        draw.text((540, 960), title[:40], fill="#9ca3af", anchor="mm")
        img.save(str(out_path), "JPEG", quality=85)
    except Exception:
        # If Pillow fails, write a minimal valid JPEG stub
        out_path.write_bytes(b"")
    return out_path


def fetch_visuals(scenes: List[Dict], job_dir: Path, update_cb) -> List[Path]:
    """For each scene try Internet Archive → Wikimedia → placeholder."""
    paths: List[Optional[Path]] = []

    with httpx.Client(timeout=12, follow_redirects=True) as client:
        for scene in scenes:
            n = scene["scene_number"]
            q = scene["visual_description"]
            out = job_dir / f"scene_{n}_footage.jpg"

            fetched = False

            # ── Internet Archive ──────────────────────────────────────────
            if not fetched:
                try:
                    r = client.get(
                        "https://archive.org/advancedsearch.php",
                        params={
                            "q": q, "mediatype": "movies",
                            "output": "json", "rows": "3",
                            "fl[]": "identifier,title",
                        },
                    )
                    docs = r.json().get("response", {}).get("docs", [])
                    if docs:
                        ident = docs[0]["identifier"]
                        thumb = client.get(f"https://archive.org/services/img/{ident}")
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
                            "gsrnamespace": "6", "gsrsearch": q,
                            "gsrlimit": "3", "prop": "imageinfo",
                            "iiprop": "url", "iiurlwidth": "800",
                            "format": "json",
                        },
                    )
                    pages = r.json().get("query", {}).get("pages", {})
                    for page in pages.values():
                        ii = page.get("imageinfo", [{}])[0]
                        img_url = ii.get("thumburl") or ii.get("url", "")
                        if img_url and img_url.lower().endswith(
                            (".jpg", ".jpeg", ".png", ".gif")
                        ):
                            img_r = client.get(img_url)
                            if img_r.status_code == 200 and len(img_r.content) > 1000:
                                out.write_bytes(img_r.content)
                                fetched = True
                                break
                except Exception:
                    pass

            # ── Placeholder ───────────────────────────────────────────────
            if not fetched:
                _make_placeholder(n, scene["title"], out)

            paths.append(out)
            update_cb(f"Fetching visuals for scene {n}/8…", 40 + n * 4)

    return paths


# ─────────────────────────────────────────────────────────────────────────────
# Step 3 — Sound effects (Freesound, optional)
# ─────────────────────────────────────────────────────────────────────────────

def fetch_sound_effects(scenes: List[Dict], job_dir: Path, update_cb) -> Dict[int, Path]:
    key = os.environ.get("FREESOUND_API_KEY", "")
    results: Dict[int, Path] = {}
    if not key:
        return results

    with httpx.Client(timeout=12, follow_redirects=True) as client:
        for scene in scenes:
            n = scene["scene_number"]
            q = scene.get("sound_effect", "cinematic music")
            try:
                r = client.get(
                    "https://freesound.org/apiv2/search/text/",
                    params={
                        "query": q, "token": key,
                        "fields": "id,name,previews",
                        "filter": "duration:[1 TO 30]",
                        "page_size": 1,
                    },
                )
                results_data = r.json().get("results", [])
                if results_data:
                    preview_url = results_data[0]["previews"].get("preview-hq-mp3", "")
                    if preview_url:
                        audio = client.get(preview_url)
                        if audio.status_code == 200:
                            p = job_dir / f"scene_{n}_sfx.mp3"
                            p.write_bytes(audio.content)
                            results[n] = p
            except Exception:
                pass
            update_cb(f"Fetching sound for scene {n}/8…", 78 + n)

    return results


# ─────────────────────────────────────────────────────────────────────────────
# Step 4 — Voiceover via edge-tts
# ─────────────────────────────────────────────────────────────────────────────

async def _generate_tts(full_script: str, voice: str, out_path: Path):
    communicate = __import__("edge_tts").Communicate(full_script, voice)
    await communicate.save(str(out_path))


def generate_voiceover(scenes: List[Dict], tone: str, job_dir: Path, update_cb) -> Path:
    voice = TONE_VOICES.get(tone, "en-US-GuyNeural")
    full_script = "\n\n".join(s["narration"] for s in scenes)
    out = job_dir / "voiceover.mp3"
    update_cb("Generating voiceover with edge-tts…", 88)
    asyncio.run(_generate_tts(full_script, voice, out))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Step 5 — ZIP packaging
# ─────────────────────────────────────────────────────────────────────────────

def package_zip(
    topic: str,
    job_id: str,
    scenes: List[Dict],
    visual_paths: List[Path],
    sfx_paths: Dict[int, Path],
    voiceover: Path,
    job_dir: Path,
) -> Path:
    # Write script.txt
    script_lines = []
    for s in scenes:
        script_lines.append(
            f"[Scene {s['scene_number']}] {s['title']} ({s['duration_seconds']}s)\n"
            f"{s['narration']}\n"
        )
    script_txt = job_dir / "script.txt"
    script_txt.write_text("\n".join(script_lines), encoding="utf-8")

    # Write metadata.txt
    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:40]
    title_meta = f"{topic}: The Untold Story | Mini Documentary"
    desc_meta = (
        f"The full story of {topic} — in under 3 minutes.\n\n"
        f"Script generated by ClipForge AI Documentary Generator.\n\n"
        f"#shorts #{slug} #documentary #history #facts"
    )
    hashtags = f"#{slug} #documentary #history #facts #shorts #viral #storytelling"
    meta_txt = job_dir / "metadata.txt"
    meta_txt.write_text(
        f"TITLE:\n{title_meta}\n\nDESCRIPTION:\n{desc_meta}\n\nHASHTAGS:\n{hashtags}\n",
        encoding="utf-8",
    )

    # Write CapCut instructions
    capcut_txt = job_dir / "capcut_instructions.txt"
    capcut_txt.write_text(CAPCUT_INSTRUCTIONS, encoding="utf-8")

    # Build ZIP
    zip_name = f"documentary_{slug}_{job_id}.zip"
    zip_path = job_dir / zip_name
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as zf:
        if voiceover.exists():
            zf.write(str(voiceover), "voiceover.mp3")
        zf.write(str(script_txt), "script.txt")
        zf.write(str(meta_txt), "metadata.txt")
        zf.write(str(capcut_txt), "capcut_instructions.txt")
        for p in visual_paths:
            if p and p.exists() and p.stat().st_size > 0:
                zf.write(str(p), p.name)
        for n, p in sfx_paths.items():
            if p.exists():
                zf.write(str(p), p.name)

    return zip_path


# ─────────────────────────────────────────────────────────────────────────────
# Main orchestrator (runs in a thread)
# ─────────────────────────────────────────────────────────────────────────────

def run_documentary(
    job_id: str,
    topic: str,
    tone: str,
    style: str,
    jobs: Dict[str, Any],
):
    def update(message: str, progress: int, **kw):
        jobs[job_id].update({"message": message, "progress": progress, **kw})

    try:
        job_dir = WORK_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        # ── Step 1: Script ────────────────────────────────────────────────
        update("Generating script from Wikipedia…", 8, status="scripting")
        scenes = fetch_wikipedia_script(topic, tone, style)
        # Persist scenes JSON for the UI
        scenes_file = job_dir / "scenes.json"
        scenes_file.write_text(json.dumps(scenes, ensure_ascii=False, indent=2))
        update(f"Script ready — {len(scenes)} scenes written", 20)

        # ── Step 2: Visuals ───────────────────────────────────────────────
        update("Fetching real footage & images…", 22, status="visuals")
        visual_paths = fetch_visuals(scenes, job_dir, update)

        # ── Step 3: Sound effects ─────────────────────────────────────────
        update("Fetching sound effects…", 78, status="sfx")
        sfx_paths = fetch_sound_effects(scenes, job_dir, update)

        # ── Step 4: Voiceover ─────────────────────────────────────────────
        update("Generating voiceover…", 88, status="voiceover")
        voiceover = generate_voiceover(scenes, tone, job_dir, update)

        # ── Step 5: ZIP ───────────────────────────────────────────────────
        update("Packaging ZIP…", 95, status="zipping")
        zip_path = package_zip(topic, job_id, scenes, visual_paths, sfx_paths, voiceover, job_dir)

        # Build scene results for UI
        scene_results = []
        for i, scene in enumerate(scenes):
            vp = visual_paths[i] if i < len(visual_paths) else None
            scene_results.append({
                **scene,
                "image_file": vp.name if vp and vp.exists() and vp.stat().st_size > 0 else None,
                "sfx_file": sfx_paths[scene["scene_number"]].name
                if scene["scene_number"] in sfx_paths else None,
            })

        slug = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:40]
        title_meta = f"{topic}: The Untold Story | Mini Documentary"
        desc_meta = (
            f"The full story of {topic} — in under 3 minutes.\n\n"
            f"Script generated by ClipForge AI Documentary Generator.\n\n"
            f"#shorts #{slug} #documentary #history #facts"
        )
        hashtags = f"#{slug} #documentary #history #facts #shorts #viral #storytelling"

        jobs[job_id].update({
            "status": "done",
            "progress": 100,
            "message": "Documentary package ready!",
            "scenes": scene_results,
            "voiceover_file": "voiceover.mp3" if voiceover.exists() else None,
            "zip_file": zip_path.name,
            "metadata": {
                "title": title_meta,
                "description": desc_meta,
                "hashtags": hashtags,
            },
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        jobs[job_id].update({
            "status": "error",
            "progress": 0,
            "message": "Failed",
            "error": str(e),
        })
