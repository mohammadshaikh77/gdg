import asyncio
import shutil
import subprocess
import traceback
from pathlib import Path
from typing import List, Optional

from gtts import gTTS

WORK_DIR = Path("/tmp/clipforge_custom")
WORK_DIR.mkdir(parents=True, exist_ok=True)

TRANSITION = 0.5  # crossfade seconds between images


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


def _make_srt(script: str, total_duration: float, work_dir: Path) -> Optional[Path]:
    words = script.split()
    if not words:
        return None

    chunk_size = 7
    chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    chunk_dur = total_duration / len(chunks)

    def fmt(s: float) -> str:
        h = int(s // 3600)
        m = int((s % 3600) // 60)
        ss = int(s % 60)
        ms = int((s % 1) * 1000)
        return f"{h:02d}:{m:02d}:{ss:02d},{ms:03d}"

    lines = []
    for i, chunk in enumerate(chunks):
        lines += [str(i + 1), f"{fmt(i * chunk_dur)} --> {fmt((i + 1) * chunk_dur)}", chunk, ""]

    srt_path = work_dir / "subs.srt"
    srt_path.write_text("\n".join(lines))
    return srt_path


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

        progress(35, "Building video clips…", "clips")
        clips = []
        for i, img in enumerate(scaled):
            out = work_dir / f"clip_{i:02d}.mp4"
            clip_dur = (img_dur + TRANSITION) if i < n - 1 else img_dur
            _run([
                "ffmpeg", "-y", "-loop", "1", "-t", str(clip_dur), "-i", str(img),
                "-vf", "scale=720:1280,setsar=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", str(out),
            ])
            clips.append(out)

        progress(55, "Combining with transitions…", "merging")
        merged = work_dir / "merged.mp4"

        if n == 1:
            shutil.copy(clips[0], merged)
        else:
            inputs = []
            for c in clips:
                inputs += ["-i", str(c)]

            scale_parts = [
                f"[{i}:v]scale=720:1280,setsar=1[v{i}]" for i in range(n)
            ]
            xfade_parts = []
            prev = "v0"
            for i in range(1, n):
                offset = i * img_dur
                out_label = f"x{i}"
                xfade_parts.append(
                    f"[{prev}][v{i}]xfade=transition=fade:"
                    f"duration={TRANSITION:.3f}:offset={offset:.3f}[{out_label}]"
                )
                prev = out_label

            fc = ";".join(scale_parts + xfade_parts)
            r = _run([
                "ffmpeg", "-y", *inputs,
                "-filter_complex", fc,
                "-map", f"[{prev}]",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                str(merged),
            ])
            if r.returncode != 0:
                # fallback: simple concat without transitions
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
        srt_path = _make_srt(script, audio_dur, work_dir)
        final = work_dir / "custom_final.mp4"

        if srt_path and srt_path.exists():
            srt_escaped = str(srt_path).replace("'", "\\'").replace(":", "\\:")
            subtitle_filter = (
                f"subtitles='{srt_escaped}':force_style='"
                "FontName=Arial,FontSize=14,PrimaryColour=&Hffffff,"
                "OutlineColour=&H000000,Outline=2,Bold=1,"
                "Alignment=2,MarginV=60'"
            )
            r = _run([
                "ffmpeg", "-y", "-i", str(with_audio),
                "-vf", subtitle_filter,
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
