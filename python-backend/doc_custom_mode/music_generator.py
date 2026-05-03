"""
Background Music Generator for Doc Studio
Synthesises cinematic audio tracks using ffmpeg's lavfi aevalsrc.
No external downloads required — all audio is generated programmatically.
"""

import subprocess
from pathlib import Path

STYLES: dict = {
    "dramatic": {
        "label": "Dramatic",
        "emoji": "🎻",
        "desc": "Deep orchestral drone with reverb swells",
        "expr": (
            "0.35*sin(2*PI*55*t)"
            "+0.22*sin(2*PI*110*t)"
            "+0.13*sin(2*PI*165*t)"
            "+0.08*sin(2*PI*82.5*t)"
            "+0.05*sin(2*PI*220*t)"
            "+0.03*sin(2*PI*27.5*t)"
        ),
        "filters": "apulsator=hz=0.15:amount=0.14,aecho=0.8:0.6:900:0.38,volume=0.8",
    },
    "uplifting": {
        "label": "Uplifting",
        "emoji": "🌅",
        "desc": "Bright major-key harmonics, inspiring feel",
        "expr": (
            "0.30*sin(2*PI*261.63*t)"
            "+0.24*sin(2*PI*329.63*t)"
            "+0.18*sin(2*PI*392*t)"
            "+0.11*sin(2*PI*523.25*t)"
            "+0.08*sin(2*PI*196*t)"
        ),
        "filters": "apulsator=hz=0.35:amount=0.07,aecho=0.7:0.5:600:0.28,volume=0.75",
    },
    "suspenseful": {
        "label": "Suspenseful",
        "emoji": "😰",
        "desc": "Dissonant wavering tones, building tension",
        "expr": (
            "0.30*sin(2*PI*220*t*(1+0.015*sin(2*PI*0.3*t)))"
            "+0.24*sin(2*PI*233.08*t*(1+0.012*sin(2*PI*0.5*t)))"
            "+0.15*sin(2*PI*164.81*t)"
            "+0.10*sin(2*PI*155.56*t)"
        ),
        "filters": "apulsator=hz=0.6:amount=0.20,aecho=0.75:0.55:1200:0.42,volume=0.80",
    },
    "ambient": {
        "label": "Ambient",
        "emoji": "🌊",
        "desc": "Soft peaceful pad, minimal and calm",
        "expr": (
            "0.26*sin(2*PI*174.61*t)"
            "+0.20*sin(2*PI*261.63*t)"
            "+0.14*sin(2*PI*349.23*t)"
            "+0.09*sin(2*PI*523.25*t)"
            "+0.07*sin(2*PI*130.81*t)"
        ),
        "filters": "apulsator=hz=0.08:amount=0.05,aecho=0.9:0.75:1600:0.52,volume=0.70",
    },
    "epic": {
        "label": "Epic",
        "emoji": "⚡",
        "desc": "Powerful multi-layer orchestral swells",
        "expr": (
            "0.30*sin(2*PI*41.2*t)"
            "+0.24*sin(2*PI*82.4*t)"
            "+0.18*sin(2*PI*123.47*t)"
            "+0.12*sin(2*PI*164.81*t)"
            "+0.08*sin(2*PI*196*t)"
            "+0.05*sin(2*PI*246.94*t)"
        ),
        "filters": "apulsator=hz=0.20:amount=0.20,aecho=0.82:0.65:1000:0.48,volume=0.85",
    },
    "mysterious": {
        "label": "Mysterious",
        "emoji": "🌌",
        "desc": "Dark wavering tones, enigmatic atmosphere",
        "expr": (
            "0.28*sin(2*PI*138.59*t*(1+0.022*sin(2*PI*0.2*t)))"
            "+0.22*sin(2*PI*185*t*(1+0.016*sin(2*PI*0.35*t)))"
            "+0.16*sin(2*PI*103.83*t)"
            "+0.10*sin(2*PI*207.65*t)"
        ),
        "filters": "apulsator=hz=0.25:amount=0.16,aecho=0.88:0.70:1400:0.52,volume=0.75",
    },
}


def generate_music(
    style: str,
    duration: float,
    output: Path,
    volume: float = 0.30,
) -> bool:
    """
    Synthesise background music for the given style and duration.
    Volume parameter (0.0-1.0) is the final mix volume (layered on top of narration).
    Returns True on success, False on failure (caller falls back to no music).
    """
    if style not in STYLES:
        return False

    s = STYLES[style]
    expr = s["expr"]
    stereo_expr = f"{expr}|{expr}"
    raw = output.with_suffix(".raw.wav")

    r1 = subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", f"aevalsrc={stereo_expr}:c=stereo",
            "-ar", "44100",
            "-t", str(duration),
            "-c:a", "pcm_s16le",
            str(raw),
        ],
        capture_output=True, text=True, timeout=90,
    )
    if r1.returncode != 0 or not raw.exists():
        return False

    final_vol = max(0.05, min(1.0, volume))
    af = s["filters"] + f",volume={final_vol}"

    r2 = subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(raw),
            "-af", af,
            "-t", str(duration),
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            str(output),
        ],
        capture_output=True, text=True, timeout=90,
    )
    return r2.returncode == 0 and output.exists()
