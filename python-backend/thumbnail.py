"""
Thumbnail generation using Pillow.
Detects the highest-motion frame via ffprobe scene score,
then overlays a dark bar with the clip title in Impact font.
"""

import re
import subprocess
from pathlib import Path
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFont
    PILLOW_OK = True
except ImportError:
    PILLOW_OK = False

FONT_PATHS = [
    "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf",
    "/usr/share/fonts/truetype/impact.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

ACCENT_COLOR = (255, 100, 0)  # bright orange


def _find_font(size: int) -> Optional["ImageFont.FreeTypeFont"]:
    for fp in FONT_PATHS:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def find_best_frame_time(video_path: Path, duration: float) -> float:
    """
    Use ffprobe scene change detection to find the highest-motion frame.
    Falls back to 1/3 of the clip duration.
    """
    fallback = max(1.0, duration * 0.33)
    try:
        cmd = [
            "ffmpeg", "-i", str(video_path),
            "-vf", "select=gt(scene\\,0.15),showinfo",
            "-vsync", "vfr",
            "-f", "null", "-",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        output = result.stderr

        best_t = fallback
        best_score = 0.0

        pts_time = None
        for line in output.split("\n"):
            m_pts = re.search(r"pts_time:([\d.]+)", line)
            if m_pts:
                pts_time = float(m_pts.group(1))
            m_score = re.search(r"scene_score=([\d.]+)", line)
            if m_score and pts_time is not None:
                score = float(m_score.group(1))
                if score > best_score and pts_time < duration:
                    best_score = score
                    best_t = pts_time

        return best_t
    except Exception:
        return fallback


def generate_thumbnail(
    video_path: Path,
    title: str,
    out_path: Path,
    duration: float,
) -> Optional[Path]:
    """
    Generate a 1080×1920 thumbnail JPEG.
    Returns out_path on success, None on failure.
    """
    if not PILLOW_OK:
        return _ffmpeg_thumb_fallback(video_path, out_path, duration)

    frame_time = find_best_frame_time(video_path, duration)
    frame_path = out_path.parent / f"_thumb_frame_{out_path.stem}.jpg"

    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-ss", str(frame_time),
                "-i", str(video_path),
                "-vframes", "1",
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                "-q:v", "2",
                str(frame_path), "-y",
            ],
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0 or not frame_path.exists():
            return _ffmpeg_thumb_fallback(video_path, out_path, duration)

        img = Image.open(frame_path).convert("RGB").resize((1080, 1920), Image.LANCZOS)
        draw = ImageDraw.Draw(img, "RGBA")

        bar_top = int(1920 * 0.68)
        draw.rectangle([(0, bar_top), (1080, 1920)], fill=(0, 0, 0, 180))

        title_clean = title.replace("#Shorts", "").strip()[:55]
        if title_clean:
            font_size = 88
            font = _find_font(font_size)
            while font_size > 36 and font:
                try:
                    bbox = draw.textbbox((0, 0), title_clean, font=font)
                    w = bbox[2] - bbox[0]
                    if w <= 1020:
                        break
                    font_size -= 6
                    font = _find_font(font_size)
                except Exception:
                    break

            if font:
                text_y = int(1920 * 0.82)
                draw.text(
                    (540, text_y),
                    title_clean,
                    font=font,
                    anchor="mm",
                    fill=(255, 255, 255),
                    stroke_width=3,
                    stroke_fill=(0, 0, 0),
                )

        accent_font = _find_font(48)
        if accent_font:
            draw.text(
                (40, bar_top + 16),
                "#SHORTS",
                font=accent_font,
                fill=ACCENT_COLOR,
                stroke_width=2,
                stroke_fill=(0, 0, 0),
            )

        img.save(str(out_path), "JPEG", quality=88)
        return out_path

    except Exception as e:
        print(f"[thumbnail] Pillow error: {e}")
        return _ffmpeg_thumb_fallback(video_path, out_path, duration)
    finally:
        try:
            if frame_path.exists():
                frame_path.unlink()
        except Exception:
            pass


def _ffmpeg_thumb_fallback(
    video_path: Path, out_path: Path, duration: float
) -> Optional[Path]:
    """Extract a single frame as thumbnail without Pillow."""
    t = max(1.0, duration * 0.33)
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-ss", str(t),
                "-i", str(video_path),
                "-vframes", "1",
                "-q:v", "3",
                str(out_path), "-y",
            ],
            capture_output=True,
            timeout=20,
        )
        return out_path if result.returncode == 0 and out_path.exists() else None
    except Exception:
        return None
