"""
Reddit Story Mode Pipeline
  1. Parse Reddit URL → fetch post via public JSON API (no auth)
  2. Gemini AI: clean up into punchy TTS narrator script
  3. gTTS: generate voice
  4. Pexels API: download portrait background footage
  5. FFmpeg: loop BG + karaoke caption cards + mix audio → 9:16 Short
"""

import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from gtts import gTTS

WORK_DIR = Path("/tmp/clipforge_reddit")
WORK_DIR.mkdir(parents=True, exist_ok=True)

_lock = threading.Lock()
FPS = 30

BG_QUERIES = {
    "minecraft":   "minecraft parkour gameplay",
    "subway":      "subway surfers endless runner",
    "cooking":     "satisfying cooking food preparation",
    "satisfying":  "oddly satisfying asmr slime",
    "nature":      "waterfall forest nature relaxing",
    "space":       "space galaxy stars timelapse",
    "city":        "city night timelapse traffic",
    "sand":        "sand art kinetic satisfying",
}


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
        return 30.0


def _video_duration(path: Path) -> float:
    r = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        return float(r.stdout.strip())
    except Exception:
        return 10.0


# ─── Step 1: Parse & fetch Reddit post ────────────────────────────────────────

def _parse_reddit_url(url: str) -> Tuple[str, str]:
    """Return (subreddit, post_id) from any Reddit URL."""
    patterns = [
        r"reddit\.com/r/([^/]+)/comments/([a-z0-9]+)",
        r"redd\.it/([a-z0-9]+)",
    ]
    for pat in patterns:
        m = re.search(pat, url, re.IGNORECASE)
        if m:
            if len(m.groups()) == 2:
                return m.group(1), m.group(2)
            else:
                return "unknown", m.group(1)
    raise ValueError(f"Cannot parse Reddit URL: {url}")


def _fetch_reddit_post(url: str) -> Dict:
    """Fetch post data from Reddit JSON API with multiple fallback endpoints."""
    sub, post_id = _parse_reddit_url(url)

    # Realistic browser headers — Reddit blocks bot user-agents
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept":          "application/json, text/html, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection":      "keep-alive",
        "Referer":         "https://www.reddit.com/",
        "DNT":             "1",
    })

    # Try multiple endpoint formats
    endpoints = [
        f"https://www.reddit.com/r/{sub}/comments/{post_id}/.json?limit=5&raw_json=1",
        f"https://old.reddit.com/r/{sub}/comments/{post_id}/.json?limit=5",
        f"https://api.reddit.com/r/{sub}/comments/{post_id}?limit=5",
        f"https://reddit.com/r/{sub}/comments/{post_id}.json?limit=5",
    ]

    last_err = None
    for endpoint in endpoints:
        try:
            r = session.get(endpoint, timeout=30, allow_redirects=True)
            if r.status_code == 200:
                data = r.json()
                post = data[0]["data"]["children"][0]["data"]
                title     = post.get("title", "")
                body      = post.get("selftext", "").strip()
                subreddit = post.get("subreddit", sub)
                upvotes   = post.get("ups", 0)
                author    = post.get("author", "unknown")

                top_comments: List[str] = []
                if len(data) > 1:
                    for child in data[1]["data"]["children"][:5]:
                        try:
                            c = child["data"]
                            if c.get("body") and c["body"] not in ("[deleted]", "[removed]"):
                                top_comments.append(c["body"][:300])
                        except Exception:
                            pass

                return {
                    "title": title,
                    "body": body[:2000] if body else "",
                    "subreddit": subreddit,
                    "upvotes": upvotes,
                    "author": author,
                    "top_comments": top_comments[:3],
                }
            last_err = f"HTTP {r.status_code}"
        except Exception as e:
            last_err = str(e)
        time.sleep(1)

    raise RuntimeError(
        f"Could not fetch Reddit post (tried {len(endpoints)} endpoints). "
        f"Last error: {last_err}. "
        f"Tip: use the 'Paste Text' option to paste the post manually."
    )


# ─── Step 2: AI script cleanup via Gemini ─────────────────────────────────────

def _call_gemini(prompt: str) -> str:
    base_url = os.getenv("AI_INTEGRATIONS_GEMINI_BASE_URL", "").rstrip("/")
    api_key  = os.getenv("AI_INTEGRATIONS_GEMINI_API_KEY", "")
    if not base_url:
        raise RuntimeError("Gemini AI integration not configured.")
    url = f"{base_url}/models/gemini-2.5-flash:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.9},
    }
    r = requests.post(url, headers=headers, json=body, timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _generate_tts_script(post: Dict) -> str:
    """Use Gemini to rewrite Reddit post as 90-130 word TTS narrator script."""
    has_comments = bool(post["top_comments"])
    comment_block = ""
    if has_comments:
        comment_block = "\n\nTop comments:\n" + "\n".join(
            f'- "{c}"' for c in post["top_comments"][:2]
        )

    prompt = f"""You are a YouTube Shorts narrator. Rewrite this Reddit post into a punchy, engaging voiceover script.

RULES:
- Start with a hook line (e.g. "So this actually happened..." or "I can't believe this is real...")
- Tell the story in a natural, conversational tone — like you're telling a friend
- 90-130 words TOTAL — short enough to fit in a 45-60 second YouTube Short
- NO emojis, NO bullet points, NO hashtags — plain spoken text only
- If it's an AskReddit post, read the best comment(s) as part of the story
- End with a reaction or cliffhanger to keep viewers watching

Reddit post from r/{post["subreddit"]}:
Title: {post["title"]}
Body: {post["body"][:800] if post["body"] else "(no body — use title only)"}{comment_block}

Return ONLY the script text. Nothing else."""

    script = _call_gemini(prompt).strip()
    # remove any markdown artifacts
    script = re.sub(r"\*\*|__|~~|`", "", script)
    script = re.sub(r"\n{3,}", "\n\n", script).strip()
    return script


# ─── Step 3: TTS voice ────────────────────────────────────────────────────────

def _generate_voice(script: str, out_path: Path):
    """gTTS → clean narration voice."""
    tts = gTTS(text=script, lang="en", slow=False, tld="com")
    tts.save(str(out_path))
    if not out_path.exists() or out_path.stat().st_size < 1000:
        raise RuntimeError("TTS generation failed.")


# ─── Step 4: Background footage from Pexels ───────────────────────────────────

def _download_pexels_video(query: str, out_path: Path) -> bool:
    """Search Pexels for portrait video and download it."""
    api_key = os.getenv("PEXELS_API_KEY", "")
    if not api_key:
        return False

    headers = {"Authorization": api_key}
    # Try portrait first, then any orientation
    for orientation in ("portrait", "landscape"):
        try:
            r = requests.get(
                "https://api.pexels.com/videos/search",
                headers=headers,
                params={
                    "query": query,
                    "per_page": 10,
                    "orientation": orientation,
                    "size": "medium",
                },
                timeout=20,
            )
            r.raise_for_status()
            videos = r.json().get("videos", [])
            if not videos:
                continue

            # Pick best file: prefer portrait 1080p or 720p
            for video in videos[:5]:
                best = None
                best_score = 0
                for vf in video.get("video_files", []):
                    w, h = vf.get("width", 0), vf.get("height", 0)
                    if vf.get("file_type") != "video/mp4":
                        continue
                    # Portrait or tall: score by resolution
                    score = h * w
                    if score > best_score:
                        best_score = score
                        best = vf

                if best and best.get("link"):
                    dl = requests.get(best["link"], stream=True, timeout=120)
                    dl.raise_for_status()
                    with open(out_path, "wb") as f:
                        for chunk in dl.iter_content(65536):
                            f.write(chunk)
                    if out_path.stat().st_size > 100_000:
                        return True
        except Exception:
            pass

    return False


def _fallback_bg(out_path: Path, duration: float):
    """Generate a dark animated gradient background as fallback."""
    _run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c=0x0d0d1a:size=720x1280:rate={FPS}",
        "-t", str(duration + 2),
        "-c:v", "libx264", "-preset", "fast", "-crf", "28",
        "-pix_fmt", "yuv420p",
        str(out_path),
    ], timeout=60)


# ─── Step 5: Build karaoke caption filters ────────────────────────────────────

def _esc_drawtext(text: str) -> str:
    return (
        text
        .replace("\\", "")
        .replace("'",  "\u2019")
        .replace(":",  " -")
        .replace("%",  " pct")
        .replace("[",  "(").replace("]", ")")
        .replace("\n", " ")
    )


def _build_caption_filters(script: str, total_duration: float) -> List[str]:
    """
    Split script into 4-word chunks and assign a time window to each.
    Returns list of drawtext filter strings.
    """
    words = script.split()
    chunk_size = 4
    chunks = [
        " ".join(words[i: i + chunk_size])
        for i in range(0, len(words), chunk_size)
    ]
    if not chunks:
        return []

    # Distribute time proportionally by word count
    total_words = len(words)
    filters = []
    elapsed = 0.0

    for chunk in chunks:
        chunk_words = len(chunk.split())
        chunk_dur = (chunk_words / total_words) * total_duration
        t_start = elapsed
        t_end   = elapsed + chunk_dur + 0.05   # tiny overlap
        elapsed += chunk_dur

        safe = _esc_drawtext(chunk)

        # Split into ≤2 lines of ≤22 chars
        c_words = safe.split()
        lines, cur = [], []
        for w in c_words:
            if len(" ".join(cur + [w])) > 22 and cur:
                lines.append(" ".join(cur))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(" ".join(cur))
        lines = lines[:2]

        font_size = 58
        line_gap  = font_size + 10

        for li, line in enumerate(reversed(lines)):
            y_pos = 160 + li * line_gap
            filters.append(
                f"drawtext=text='{line}':"
                f"fontsize={font_size}:fontcolor=white@0.97:"
                f"borderw=5:bordercolor=0x000000EE:"
                f"shadowx=3:shadowy=3:shadowcolor=0x00000088:"
                f"x=(w-text_w)/2:y=h-{y_pos}:"
                f"enable='between(t,{t_start:.3f},{t_end:.3f})'"
            )

    return filters


# ─── Step 6: Compose final video ─────────────────────────────────────────────

def _compose_video(
    bg_path: Path,
    voice_path: Path,
    script: str,
    subreddit: str,
    title: str,
    out_path: Path,
):
    voice_dur = _audio_duration(voice_path) + 0.5
    bg_dur    = _video_duration(bg_path)

    cap_filters = _build_caption_filters(script, voice_dur - 0.5)

    # Subreddit header pill at top
    safe_sub   = _esc_drawtext(f"r/{subreddit}")
    safe_title = _esc_drawtext(title[:55] + ("…" if len(title) > 55 else ""))

    video_filters = [
        "scale=720:1280:force_original_aspect_ratio=increase",
        "crop=720:1280",
        f"fps={FPS}",
        # Slightly darken BG so captions pop
        "eq=brightness=-0.12:contrast=1.05",
        # Semi-transparent dark bar at top for subreddit label
        "drawbox=x=0:y=40:w=iw:h=80:color=0x00000099:t=fill",
        # Subreddit pill
        f"drawtext=text='{safe_sub}':"
        f"fontsize=30:fontcolor=0xFF4500:fontcolor_expr=0xFF4500:"
        f"borderw=2:bordercolor=0x000000AA:"
        f"x=30:y=58",
        # Post title (truncated)
        f"drawtext=text='{safe_title}':"
        f"fontsize=24:fontcolor=white@0.9:"
        f"borderw=2:bordercolor=0x000000AA:"
        f"x=30:y=92",
    ] + cap_filters

    vf = ",".join(video_filters)

    # audio: bg at 8% + voice at full
    filter_complex = (
        f"[0:a]volume=0.08[bga];"
        f"[bga][1:a]amix=inputs=2:duration=second:normalize=0[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1",
        "-i", str(bg_path),
        "-i", str(voice_path),
        "-filter_complex", filter_complex,
        "-vf", vf,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-c:a", "aac", "-b:a", "128k",
        "-t", str(voice_dur),
        "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    result = _run(cmd, timeout=300)
    if result.returncode != 0:
        # Retry without bg audio (bg might not have audio stream)
        filter_complex2 = "[1:a]volume=1.0[aout]"
        cmd2 = [
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", str(bg_path),
            "-i", str(voice_path),
            "-filter_complex", filter_complex2,
            "-vf", vf,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k",
            "-t", str(voice_dur),
            "-pix_fmt", "yuv420p",
            str(out_path),
        ]
        result2 = _run(cmd2, timeout=300)
        if result2.returncode != 0:
            raise RuntimeError(f"FFmpeg failed:\n{result2.stderr[-600:]}")


# ─── Main pipeline ────────────────────────────────────────────────────────────

def run_reddit(job_id: str, reddit_url: str, bg_style: str, jobs: Dict, manual_text: str = ""):
    job_dir = WORK_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    def upd(**kw):
        _upd(jobs, job_id, **kw)

    try:
        # ── 1. Fetch Reddit post (or use provided manual text) ───────────
        upd(status="fetching", message="Fetching Reddit post…", progress=5)
        if manual_text and manual_text.strip():
            # User pasted the post text directly — skip URL fetch
            lines = manual_text.strip().splitlines()
            post = {
                "title":        lines[0][:200] if lines else "Reddit Story",
                "body":         "\n".join(lines[1:])[:2000] if len(lines) > 1 else manual_text.strip()[:2000],
                "subreddit":    "reddit",
                "upvotes":      0,
                "author":       "unknown",
                "top_comments": [],
            }
        else:
            post = _fetch_reddit_post(reddit_url)
        upd(
            post_title=post["title"],
            subreddit=post["subreddit"],
            message=f"Got post: {post['title'][:60]}",
            progress=15,
        )

        # ── 2. AI script ──────────────────────────────────────────────────
        upd(status="scripting", message="Writing narrator script with AI…", progress=16)
        script = _generate_tts_script(post)
        word_count = len(script.split())
        upd(
            script=script,
            message=f"Script ready — {word_count} words.",
            progress=28,
        )

        # ── 3. Voice ──────────────────────────────────────────────────────
        upd(status="voice", message="Generating voiceover…", progress=29)
        voice_path = job_dir / "voice.mp3"
        _generate_voice(script, voice_path)
        dur = _audio_duration(voice_path)
        upd(message=f"Voice ready — {dur:.0f}s.", progress=42)

        # ── 4. Background video ───────────────────────────────────────────
        upd(status="background", message="Downloading background footage…", progress=43)
        bg_path = job_dir / "background.mp4"
        query = BG_QUERIES.get(bg_style, BG_QUERIES["minecraft"])
        ok = _download_pexels_video(query, bg_path)
        if not ok:
            upd(message="Pexels unavailable — generating fallback background…", progress=50)
            _fallback_bg(bg_path, dur)
        else:
            upd(message="Background footage downloaded.", progress=60)

        # ── 5. Compose ────────────────────────────────────────────────────
        upd(status="composing", message="Composing final video…", progress=62)
        out_path = job_dir / "reddit_short.mp4"
        _compose_video(bg_path, voice_path, script, post["subreddit"], post["title"], out_path)

        if not out_path.exists() or out_path.stat().st_size < 200_000:
            raise RuntimeError("Output video too small or missing.")

        r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                  "-of", "default=noprint_wrappers=1:nokey=1", str(out_path)])
        total_dur = float(r.stdout.strip()) if r.stdout.strip() else 0

        upd(
            status="done",
            message=f"Short ready! ({total_dur:.0f}s)",
            progress=100,
            video_file=f"reddit-media/{job_id}/reddit_short.mp4",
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
