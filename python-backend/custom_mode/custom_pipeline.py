import asyncio
import shutil
import subprocess
import traceback
from pathlib import Path
from typing import List, Optional

from gtts import gTTS

WORK_DIR = Path("/tmp/clipforge_custom")
WORK_DIR.mkdir(parents=True, exist_ok=True)

TRANSITION = 0.6  # crossfade seconds between images

# Cycle through these xfade transitions for variety
XFADE_TRANSITIONS = [
    "fade",
    "slideleft",
    "slideright",
    "circleopen",
    "dissolve",
    "wipeleft",
    "wiperight",
    "slideup",
]

# Ken Burns: alternating zoom directions for each image
# Each tuple is (zoom_expr, x_expr, y_expr)
ZOOM_STYLES = [
    # 0: slow zoom IN — centre
    (
        "min(zoom+0.0006,1.12)",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),
    # 1: slow zoom OUT — centre
    (
        "if(eq(on,1),1.12,max(1,zoom-0.0006))",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),
    # 2: zoom IN + drift up
    (
        "min(zoom+0.0006,1.12)",
        "iw/2-(iw/zoom/2)",
        "ih*0.35-(ih/zoom/2)",
    ),
    # 3: zoom IN + drift down
    (
        "min(zoom+0.0006,1.12)",
        "iw/2-(iw/zoom/2)",
        "ih*0.65-(ih/zoom/2)",
    ),
]


def _run(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def _get_duration(path: Path) -> float:
    import json as _j
    r = _run([
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_streams", str(path),
    ])
    try:
        data = _j.loads(r.stdout)
        for s in data.get("streams", []):
            if s.get("duration"):
                return float(s["duration"])
    except Exception:
        pass
    return 30.0


def _generate_voice(script: str, work_dir: Path, voice: str) -> Path:
    raw_mp3 = work_dir / "voice.raw.mp3"
    final_mp3 = work_dir / "voice.mp3"

    voice_map = {
        "deep_male": ("en-US-ChristopherNeural", "+5%", "-8Hz"),
        "female":    ("en-US-JennyNeural",       "+5%", "+0Hz"),
        "british":   ("en-GB-RyanNeural",         "+5%", "-4Hz"),
        "child":     ("en-US-AnaNeural",          "+5%", "+0Hz"),
    }
    voice_name, rate, pitch = voice_map.get(voice, voice_map["deep_male"])

    async def _synth():
        import edge_tts
        c = edge_tts.Communicate(text=script, voice=voice_name, rate=rate, pitch=pitch)
        await c.save(str(raw_mp3))

    try:
        asyncio.run(_synth())
    except Exception:
        gTTS(text=script, lang="en").save(str(raw_mp3))

    _run([
        "ffmpeg", "-y", "-i", str(raw_mp3),
        "-af", "volume=1.3", "-ar", "44100", str(final_mp3),
    ])
    return final_mp3


def _make_ass(script: str, total_duration: float, work_dir: Path) -> Optional[Path]:
    """Generate an ASS subtitle file with proper margins so text never overflows
    a 720x1280 portrait canvas.

    PlayResX=720, MarginL=50, MarginR=50  →  600px usable width.
    WrapStyle=1 (smart wrap) handles long lines automatically.
    FontSize=38 at PlayResY=1280 means ~38px rendered on the final video.
    """
    words = script.split()
    if not words:
        return None

    # 6-word chunks for comfortable reading pace
    chunk_size = 6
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
        "PlayResX: 720\n"
        "PlayResY: 1280\n"
        "WrapStyle: 1\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # White text, black outline, semi-transparent black box, bold, bottom-center
        # MarginL=50 MarginR=50 leaves 620px — text wraps safely within 720px
        "Style: Default,Arial,38,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H80000000,1,0,0,0,100,100,0,0,1,2,1,2,50,50,80,1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogues = []
    for i, chunk in enumerate(chunks):
        # Escape curly braces (ASS override tags) in user text
        text = chunk.replace("{", "").replace("}", "")
        dialogues.append(
            f"Dialogue: 0,{fmt(i * chunk_dur)},{fmt((i + 1) * chunk_dur)},"
            f"Default,,0,0,0,,{text}"
        )

    ass_path = work_dir / "subs.ass"
    ass_path.write_text(header + "\n".join(dialogues))
    return ass_path


def run_custom(job_id: str, image_paths: List[Path], script: str, voice: str, jobs: dict):
    def progress(pct: int, msg: str, status: str = None):
        jobs[job_id]["progress"] = pct
        jobs[job_id]["message"] = msg
        if status:
            jobs[job_id]["status"] = status

    try:
        work_dir = WORK_DIR / job_id
        work_dir.mkdir(parents=True, exist_ok=True)
        n = len(image_paths)

        progress(5, "Generating voiceover…", "voice")
        audio_path = _generate_voice(script, work_dir, voice)
        audio_dur = _get_duration(audio_path)
        if audio_dur <= 0:
            audio_dur = 30.0
        img_dur = audio_dur / n

        progress(20, "Processing images…", "images")
        scaled = []
        for i, img in enumerate(image_paths):
            out = work_dir / f"scaled_{i:02d}.jpg"
            _run([
                "ffmpeg", "-y", "-i", str(img),
                "-vf",
                "scale=720:1280:force_original_aspect_ratio=decrease,"
                "pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1",
                "-q:v", "2", str(out),
            ])
            scaled.append(out)

        progress(35, "Adding zoom effects to images…", "clips")
        clips = []
        for i, img in enumerate(scaled):
            out = work_dir / f"clip_{i:02d}.mp4"
            clip_dur = (img_dur + TRANSITION) if i < n - 1 else img_dur
            total_frames = max(30, int(clip_dur * 30))

            # Pick Ken Burns style cycling through ZOOM_STYLES
            zoom_expr, x_expr, y_expr = ZOOM_STYLES[i % len(ZOOM_STYLES)]

            # Upscale 15% first so zoompan never hits black borders
            vf = (
                "scale=828:1474:force_original_aspect_ratio=increase,"
                "crop=828:1474,"
                f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}'"
                f":d={total_frames}:s=720x1280:fps=30,"
                "setsar=1"
            )
            r = _run([
                "ffmpeg", "-y", "-loop", "1", "-t", str(clip_dur),
                "-i", str(img),
                "-vf", vf,
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                str(out),
            ])
            if r.returncode != 0:
                # Fallback: plain scaled clip (no zoom) if zoompan fails
                _run([
                    "ffmpeg", "-y", "-loop", "1", "-t", str(clip_dur),
                    "-i", str(img),
                    "-vf", "scale=720:1280,setsar=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                    str(out),
                ])
            clips.append(out)
            progress(35 + int(20 * (i + 1) / n), f"Zoom effect {i+1}/{n}…", "clips")

        progress(55, "Combining with cinematic transitions…", "merging")
        merged = work_dir / "merged.mp4"

        if n == 1:
            shutil.copy(clips[0], merged)
        else:
            inputs = []
            for c in clips:
                inputs += ["-i", str(c)]

            # No extra scale needed — clips are already 720x1280 from zoompan
            xfade_parts = []
            prev = "0:v"
            for i in range(1, n):
                offset = i * img_dur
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
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                str(merged),
            ])
            if r.returncode != 0:
                # Fallback: plain concat without transitions
                txt = work_dir / "concat.txt"
                txt.write_text("\n".join(f"file '{c}'" for c in clips))
                _run([
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(txt),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(merged),
                ])

        progress(70, "Adding voiceover…", "audio")
        with_audio = work_dir / "with_audio.mp4"
        _run([
            "ffmpeg", "-y", "-i", str(merged), "-i", str(audio_path),
            "-c:v", "copy", "-c:a", "aac", "-shortest", str(with_audio),
        ])

        progress(82, "Burning subtitles…", "subtitles")
        ass_path = _make_ass(script, audio_dur, work_dir)
        final = work_dir / "custom_final.mp4"

        if ass_path and ass_path.exists():
            # ASS filter uses the full style definition — no force_style needed
            ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
            r = _run([
                "ffmpeg", "-y", "-i", str(with_audio),
                "-vf", f"ass={ass_escaped}",
                "-c:v", "libx264", "-c:a", "copy", "-pix_fmt", "yuv420p",
                str(final),
            ])
            if r.returncode != 0:
                shutil.copy(with_audio, final)
        else:
            shutil.copy(with_audio, final)

        dur = _get_duration(final)
        jobs[job_id].update({
            "status": "done",
            "progress": 100,
            "message": f"Custom video ready! ({round(dur, 1)}s)",
            "video_file": f"{job_id}/custom_final.mp4",
            "duration": round(dur, 1),
        })

    except Exception as e:
        jobs[job_id].update({
            "status": "error",
            "progress": 0,
            "message": "Failed",
            "error": str(e) + "\n" + traceback.format_exc(),
        })
