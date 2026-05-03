"""
Doc Studio Pipeline — Custom Documentary Mode
User uploads images + video clips in order, provides a script.
Output: 1280x720 landscape MP4 with voiceover, cinematic transitions,
        Ken Burns on images, color grade, and ASS subtitles.
"""

import asyncio
import shutil
import subprocess
import traceback
from pathlib import Path
from typing import List, Optional, Tuple

from gtts import gTTS
from doc_custom_mode.music_generator import generate_music

WORK_DIR = Path("/tmp/clipforge_doc_custom")
WORK_DIR.mkdir(parents=True, exist_ok=True)

FPS = 30
OUT_W, OUT_H = 1280, 720
TRANSITION = 0.6  # xfade duration in seconds

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv"}

XFADE_TRANSITIONS = [
    "fade", "slideleft", "slideright", "circleopen",
    "dissolve", "wipeleft", "wiperight", "slideup",
]

# Ken Burns styles for landscape (1280x720)
# Input is upscaled ~15% → 1472x828 so zoompan never hits black borders
ZOOM_STYLES = [
    ("min(zoom+0.0005,1.12)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    ("if(eq(on,1),1.12,max(1,zoom-0.0005))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    ("min(zoom+0.0005,1.12)", "iw*0.3-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    ("min(zoom+0.0005,1.12)", "iw*0.7-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
]


def _run(cmd: list, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _get_duration(path: Path) -> float:
    import json as _j
    r = _run(["ffprobe", "-v", "quiet", "-print_format", "json",
               "-show_streams", str(path)])
    try:
        data = _j.loads(r.stdout)
        for s in data.get("streams", []):
            if s.get("duration"):
                return float(s["duration"])
    except Exception:
        pass
    return 10.0


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


def _generate_voice(script: str, work_dir: Path, voice: str) -> Path:
    raw_mp3 = work_dir / "voice.raw.mp3"
    final_mp3 = work_dir / "voice.mp3"

    voice_map = {
        "deep_male":     ("en-US-ChristopherNeural", "+5%", "-8Hz"),
        "female":        ("en-US-JennyNeural",       "+5%", "+0Hz"),
        "british":       ("en-GB-RyanNeural",        "+5%", "-4Hz"),
        "narrator":      ("en-US-GuyNeural",         "+0%", "-4Hz"),
        "indian_male":   ("en-IN-PrabhatNeural",     "+0%", "+0Hz"),
        "indian_female": ("en-IN-NeerjaNeural",      "+0%", "+2Hz"),
    }
    voice_name, rate, pitch = voice_map.get(voice, voice_map["narrator"])

    async def _synth():
        import edge_tts
        c = edge_tts.Communicate(text=script, voice=voice_name, rate=rate, pitch=pitch)
        await c.save(str(raw_mp3))

    try:
        asyncio.run(_synth())
    except Exception:
        gTTS(text=script, lang="en").save(str(raw_mp3))

    _run(["ffmpeg", "-y", "-i", str(raw_mp3),
          "-af", "volume=1.3", "-ar", "44100", str(final_mp3)])
    return final_mp3


def _make_ass(script: str, total_duration: float, work_dir: Path) -> Optional[Path]:
    """Landscape ASS subtitles: PlayResX=1280, wider safe zone."""
    words = script.split()
    if not words:
        return None

    chunk_size = 10  # more words per chunk for landscape widescreen
    chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    chunk_dur = total_duration / len(chunks)

    def fmt(s: float) -> str:
        h = int(s // 3600)
        m = int((s % 3600) // 60)
        ss = s % 60
        return f"{h}:{m:02d}:{ss:05.2f}"

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1280\n"
        "PlayResY: 720\n"
        "WrapStyle: 1\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # FontSize=44, MarginL/R=100 → 1080px usable width out of 1280px
        "Style: Default,Arial,44,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H90000000,1,0,0,0,100,100,0,0,1,2,1,2,100,100,55,1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogues = []
    for i, chunk in enumerate(chunks):
        text = chunk.replace("{", "").replace("}", "")
        dialogues.append(
            f"Dialogue: 0,{fmt(i * chunk_dur)},{fmt((i + 1) * chunk_dur)},"
            f"Default,,0,0,0,,{text}"
        )

    ass_path = work_dir / "subs.ass"
    ass_path.write_text(header + "\n".join(dialogues))
    return ass_path


def _build_image_clip(img: Path, out: Path, duration: float, zoom_idx: int):
    """Ken Burns zoom on a still image → 1280x720 MP4 clip."""
    total_frames = max(FPS, int(duration * FPS))
    zoom_expr, x_expr, y_expr = ZOOM_STYLES[zoom_idx % len(ZOOM_STYLES)]

    vf = (
        f"scale={OUT_W + 192}:{OUT_H + 108}:force_original_aspect_ratio=increase,"
        f"crop={OUT_W + 192}:{OUT_H + 108},"
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}'"
        f":d={total_frames}:s={OUT_W}x{OUT_H}:fps={FPS},"
        "setsar=1"
    )
    r = _run([
        "ffmpeg", "-y", "-loop", "1", "-t", str(duration),
        "-i", str(img),
        "-vf", vf,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
        str(out),
    ], timeout=180)
    if r.returncode != 0:
        # Fallback: plain scaled image
        _run([
            "ffmpeg", "-y", "-loop", "1", "-t", str(duration),
            "-i", str(img),
            "-vf", f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
                   f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
            str(out),
        ])


def _build_video_clip(vid: Path, out: Path, duration: float):
    """Transcode a video clip → 1280x720 trimmed/looped to exact duration."""
    src_dur = _get_duration(vid)
    loop = ["-stream_loop", "-1"] if src_dur < duration else []
    _run([
        "ffmpeg", "-y", *loop, "-i", str(vid),
        "-t", str(duration),
        "-vf", f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
               f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
               "setsar=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-an",  # strip audio — we add voiceover later
        str(out),
    ], timeout=180)


def _cinematic_grade(vf_base: str = "") -> str:
    """Cinematic color grade filter string."""
    grade = "eq=contrast=1.08:brightness=0.02:saturation=0.85,vignette=PI/6"
    return f"{vf_base},{grade}" if vf_base else grade


def _apply_chapter_title(clip_path: Path, title: str, work_dir: Path, idx: int) -> Path:
    """Burn a bold chapter title card overlay on the first 3 seconds of a clip."""
    if not title.strip():
        return clip_path

    out = work_dir / f"seg_{idx:03d}_titled.mp4"
    # Escape chars that break ffmpeg drawtext
    safe = (
        title.strip()
        .replace("\\", "\\\\")
        .replace("'", "\u2019")   # curly apostrophe — avoids shell quoting issues
        .replace(":", "\\:")
        .replace("%", "\\%")
    )
    # Two-layer effect:
    #  1) semi-transparent dark bar behind text  (drawbox)
    #  2) large white text centred  (drawtext)
    #  3) thin teal accent line just above text  (drawbox, teal)
    # All visible for first 3 s, matched with a gentle fade-in via alpha trick.
    bar_h = 110   # height of dark backing bar
    bar_y = f"(h-{bar_h})/2"
    text_y = f"(h-text_h)/2"
    accent_y = f"(h-{bar_h})/2"

    vf = (
        f"drawbox=x=0:y={bar_y}:w=iw:h={bar_h}:color=black@0.72:t=fill:enable='between(t,0,3)',"
        f"drawbox=x=0:y={accent_y}:w=iw:h=4:color=0x06b6d4@1:t=fill:enable='between(t,0,3)',"
        f"drawtext=text='{safe}':fontsize=62:fontcolor=white:x=(w-text_w)/2:y={text_y}:"
        f"enable='between(t,0,3)':shadowcolor=black@0.9:shadowx=2:shadowy=2:"
        f"fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    )

    r = _run([
        "ffmpeg", "-y", "-i", str(clip_path),
        "-vf", vf,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "copy",
        str(out),
    ], timeout=180)

    if r.returncode == 0 and out.exists():
        return out

    # Fallback: try without explicit font path
    vf_nofont = (
        f"drawbox=x=0:y={bar_y}:w=iw:h={bar_h}:color=black@0.72:t=fill:enable='between(t,0,3)',"
        f"drawbox=x=0:y={accent_y}:w=iw:h=4:color=0x06b6d4@1:t=fill:enable='between(t,0,3)',"
        f"drawtext=text='{safe}':fontsize=62:fontcolor=white:x=(w-text_w)/2:y={text_y}:"
        f"enable='between(t,0,3)':shadowcolor=black@0.9:shadowx=2:shadowy=2"
    )
    r2 = _run([
        "ffmpeg", "-y", "-i", str(clip_path),
        "-vf", vf_nofont,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "copy",
        str(out),
    ], timeout=180)

    return out if (r2.returncode == 0 and out.exists()) else clip_path


def _make_title_card(
    title: str,
    subtitle: str,
    duration: float,
    output: Path,
    card_type: str = "intro",   # "intro" | "outro"
) -> bool:
    """Render a cinematic black title card with teal accent + fade in/out."""
    title_safe    = title.strip().replace("\\", "\\\\").replace("'", "\u2019").replace(":", "\\:").replace("%", "\\%")
    subtitle_safe = subtitle.strip().replace("\\", "\\\\").replace("'", "\u2019").replace(":", "\\:").replace("%", "\\%")

    fade = min(0.55, duration / 5)
    bar_y = "(h/2 - 3)" if card_type == "intro" else "(h/2 + 40)"

    vf_parts = [
        # teal accent line
        f"drawbox=x=0:y={bar_y}:w=iw:h=3:color=0x06b6d4@0.9:t=fill",
    ]
    if title_safe:
        vf_parts.append(
            f"drawtext=text='{title_safe}':fontsize=68:fontcolor=white:"
            f"x=(w-text_w)/2:y=(h-text_h)/2-36:"
            f"shadowcolor=black@0.95:shadowx=3:shadowy=3"
        )
    if subtitle_safe:
        vf_parts.append(
            f"drawtext=text='{subtitle_safe}':fontsize=30:fontcolor=#9ca3af:"
            f"x=(w-text_w)/2:y=(h)/2+30:"
            f"shadowcolor=black@0.8:shadowx=1:shadowy=1"
        )
    # fade in + fade out
    vf_parts += [
        f"fade=t=in:st=0:d={fade}",
        f"fade=t=out:st={duration - fade:.3f}:d={fade}",
    ]
    vf = ",".join(vf_parts)

    # Generate title card with a silent audio track so concat works
    r = _run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=black:s={OUT_W}x{OUT_H}:r={FPS}",
        "-f", "lavfi", "-i", "aevalsrc=0:c=stereo:r=44100",
        "-vf", vf,
        "-t", str(duration),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k",
        str(output),
    ], timeout=60)
    return r.returncode == 0 and output.exists()


def _concat_with_cards(
    main_video: Path,
    intro: Optional[Path],
    outro: Optional[Path],
    work_dir: Path,
) -> Path:
    """Concatenate optional intro card + main video + optional outro card."""
    inputs_list: List[Path] = []
    if intro and intro.exists():
        inputs_list.append(intro)
    inputs_list.append(main_video)
    if outro and outro.exists():
        inputs_list.append(outro)

    if len(inputs_list) == 1:
        return main_video   # nothing to do

    n = len(inputs_list)
    ffmpeg_inputs = []
    for p in inputs_list:
        ffmpeg_inputs += ["-i", str(p)]

    stream_pairs = "".join(f"[{i}:v][{i}:a]" for i in range(n))
    fc = f"{stream_pairs}concat=n={n}:v=1:a=1[vout][aout]"

    out = work_dir / "with_cards.mp4"
    r = _run([
        "ffmpeg", "-y", *ffmpeg_inputs,
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        str(out),
    ], timeout=600)

    return out if (r.returncode == 0 and out.exists()) else main_video


def run_doc_custom(
    job_id: str,
    media_paths: List[Tuple[Path, str]],   # (path, "image"|"video")
    script: str,
    voice: str,
    jobs: dict,
    chapter_titles: Optional[List[str]] = None,
    music_style: str = "none",
    music_volume: float = 0.28,
    intro_title: str = "",
    intro_subtitle: str = "",
    outro_text: str = "",
):
    def progress(pct: int, msg: str, status: str = None):
        jobs[job_id]["progress"] = pct
        jobs[job_id]["message"] = msg
        if status:
            jobs[job_id]["status"] = status

    try:
        work_dir = WORK_DIR / job_id
        work_dir.mkdir(parents=True, exist_ok=True)
        n = len(media_paths)

        progress(5, "Generating voiceover…", "voice")
        audio_path = _generate_voice(script, work_dir, voice)
        audio_dur = _get_duration(audio_path)
        if audio_dur <= 0:
            audio_dur = 60.0

        # Each segment gets equal share of the narration duration
        slot_dur = audio_dur / n

        progress(20, "Processing media segments…", "media")
        clips: List[Path] = []
        zoom_counter = 0

        for i, (mpath, mtype) in enumerate(media_paths):
            out = work_dir / f"seg_{i:03d}.mp4"
            # Add extra overlap for xfade transitions (except last clip)
            clip_dur = (slot_dur + TRANSITION) if i < n - 1 else slot_dur

            if mtype == "image":
                _build_image_clip(mpath, out, clip_dur, zoom_counter)
                zoom_counter += 1
            else:
                _build_video_clip(mpath, out, clip_dur)

            # Burn chapter title overlay if provided
            if chapter_titles and i < len(chapter_titles) and chapter_titles[i]:
                out = _apply_chapter_title(out, chapter_titles[i], work_dir, i)

            clips.append(out)
            pct = 20 + int(35 * (i + 1) / n)
            progress(pct, f"Processing segment {i+1}/{n}…", "media")

        progress(60, "Assembling with cinematic transitions…", "merging")
        merged = work_dir / "merged.mp4"

        if n == 1:
            shutil.copy(clips[0], merged)
        else:
            inputs = []
            for c in clips:
                inputs += ["-i", str(c)]

            xfade_parts = []
            prev = "0:v"
            for i in range(1, n):
                offset = i * slot_dur
                out_label = f"x{i}"
                trans = XFADE_TRANSITIONS[(i - 1) % len(XFADE_TRANSITIONS)]
                xfade_parts.append(
                    f"[{prev}][{i}:v]xfade=transition={trans}:"
                    f"duration={TRANSITION:.3f}:offset={offset:.3f}[{out_label}]"
                )
                prev = out_label

            fc = ";".join(xfade_parts)
            r = _run([
                "ffmpeg", "-y", *inputs,
                "-filter_complex", fc,
                "-map", f"[{prev}]",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
                str(merged),
            ], timeout=600)

            if r.returncode != 0:
                # Fallback: simple concat
                txt = work_dir / "concat.txt"
                txt.write_text("\n".join(f"file '{c}'" for c in clips))
                _run([
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(txt),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(merged),
                ], timeout=600)

        progress(72, "Applying cinematic grade + voiceover…", "audio")

        # Optionally generate background music
        music_path: Optional[Path] = None
        if music_style and music_style != "none":
            progress(74, f"Synthesising {music_style} background music…", "music")
            music_path = work_dir / "bgmusic.aac"
            ok = generate_music(music_style, audio_dur + 2.0, music_path, volume=music_volume)
            if not ok:
                music_path = None

        # Apply color grade + mix narration + optional music
        graded = work_dir / "graded.mp4"

        if music_path and music_path.exists():
            # Three-input mix: video, narration, background music
            # narration at full weight; music at 0.35 relative to narration
            _run([
                "ffmpeg", "-y",
                "-i", str(merged),
                "-i", str(audio_path),
                "-i", str(music_path),
                "-filter_complex",
                f"[1:a][2:a]amix=inputs=2:duration=first:weights=1 {music_volume}[aout];"
                f"{_cinematic_grade()}[vout]",
                "-map", "[vout]",
                "-map", "[aout]",
                "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                str(graded),
            ], timeout=600)
            # Fallback if filter_complex approach fails
            if not graded.exists():
                _run([
                    "ffmpeg", "-y",
                    "-i", str(merged), "-i", str(audio_path),
                    "-vf", _cinematic_grade(),
                    "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-shortest",
                    str(graded),
                ], timeout=600)
        else:
            _run([
                "ffmpeg", "-y",
                "-i", str(merged), "-i", str(audio_path),
                "-vf", _cinematic_grade(),
                "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                str(graded),
            ], timeout=600)

        progress(85, "Burning subtitles…", "subtitles")
        ass_path = _make_ass(script, audio_dur, work_dir)
        subbed = work_dir / "subbed.mp4"

        if ass_path and ass_path.exists():
            ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
            r = _run([
                "ffmpeg", "-y", "-i", str(graded),
                "-vf", f"ass={ass_escaped}",
                "-c:v", "libx264", "-crf", "20", "-c:a", "copy",
                "-pix_fmt", "yuv420p", str(subbed),
            ], timeout=600)
            if r.returncode != 0:
                shutil.copy(graded, subbed)
        else:
            shutil.copy(graded, subbed)

        # ── Intro / Outro title cards ─────────────────────────────────────────
        intro_card: Optional[Path] = None
        outro_card: Optional[Path] = None

        if intro_title.strip():
            progress(90, "Creating intro title card…", "cards")
            intro_card = work_dir / "intro_card.mp4"
            ok = _make_title_card(intro_title, intro_subtitle, 4.0, intro_card, "intro")
            if not ok:
                intro_card = None

        if outro_text.strip():
            progress(92, "Creating outro credits card…", "cards")
            outro_card = work_dir / "outro_card.mp4"
            ok = _make_title_card(outro_text, "", 5.0, outro_card, "outro")
            if not ok:
                outro_card = None

        final = work_dir / "doc_custom_final.mp4"
        if intro_card or outro_card:
            progress(94, "Assembling intro + documentary + outro…", "cards")
            assembled = _concat_with_cards(subbed, intro_card, outro_card, work_dir)
            shutil.copy(assembled, final)
        else:
            shutil.copy(subbed, final)

        dur = _get_duration(final)
        jobs[job_id].update({
            "status": "done",
            "progress": 100,
            "message": f"Documentary ready! ({round(dur, 1)}s · {round(dur/60, 1)} min)",
            "video_file": f"{job_id}/doc_custom_final.mp4",
            "duration": round(dur, 1),
        })

    except Exception as e:
        jobs[job_id].update({
            "status": "error",
            "progress": 0,
            "message": "Failed",
            "error": str(e) + "\n" + traceback.format_exc(),
        })
