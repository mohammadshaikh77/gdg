"""
ASS karaoke caption generation.
Produces Impact-font, bottom-aligned, word-by-word highlighted subtitles.
"""

import re
from pathlib import Path
from typing import List, Dict, Optional

ENERGY_WORDS = {
    "amazing", "incredible", "insane", "crazy", "shocking", "unbelievable",
    "legendary", "epic", "explosive", "devastating", "impossible", "absolutely",
    "literally", "destroyed", "catastrophic", "revolutionary", "mind", "blowing",
    "never", "always", "worst", "best", "greatest", "terrifying", "brilliant",
    "genius", "disaster", "instantly", "secret", "truth", "suddenly", "finally",
}

ASS_HEADER = """\
[Script Info]
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: 1080
PlayResY: 1920
Video Aspect Ratio: 0.5625

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Impact,88,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,120,1
Style: Highlight,Impact,88,&H0000FFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,120,1
Style: Energy,Impact,88,&H000000FF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_ts(t: float) -> str:
    """Convert seconds to ASS timestamp format H:MM:SS.cs"""
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    cs = int(round((t % 1) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def original_to_output_time(t: float, speed_map: List) -> float:
    """
    Adjust a caption timestamp from original-video time to
    speed-ramped output time.
    speed_map: list of (seg_start, seg_end, speed) in ORIGINAL time.
    """
    if not speed_map:
        return t
    output_t = 0.0
    for seg_start, seg_end, speed in speed_map:
        if t <= seg_start:
            break
        seg_dur = seg_end - seg_start
        if t >= seg_end:
            output_t += seg_dur / speed
        else:
            output_t += (t - seg_start) / speed
            break
    return output_t


def build_ass_captions(
    words: List[Dict],
    time_offset: float,
    speed_map: Optional[List] = None,
    chunk_size: int = 4,
) -> List[str]:
    """
    Build ASS Dialogue lines for karaoke-style captions.

    words: [{"start": float, "end": float, "word": str}, ...]
    time_offset: subtract this from word timestamps (clip start time in source)
    speed_map: from apply_speed_ramp — used to shift timestamps after ramping
    chunk_size: words per subtitle line (3–5)
    """
    if not words:
        return []

    speed_map = speed_map or []

    # Chunk words
    chunks = [words[i: i + chunk_size] for i in range(0, len(words), chunk_size)]

    events = []
    for chunk in chunks:
        if not chunk:
            continue

        raw_start = max(0.0, chunk[0]["start"] - time_offset)
        raw_end = max(raw_start + 0.05, chunk[-1]["end"] - time_offset)

        adj_start = original_to_output_time(raw_start, speed_map)
        adj_end = original_to_output_time(raw_end, speed_map)
        if adj_end <= adj_start:
            adj_end = adj_start + 0.5

        parts = []
        for i, w in enumerate(chunk):
            clean = w["word"].strip().upper()
            if not clean:
                continue

            # Each word's kf duration stretches from THIS word's start to the
            # NEXT word's start (covering the gap/pause between words).
            # For the last word, use its own end time.
            # This makes the highlight wait for the real lip-sync moment.
            if i < len(chunk) - 1:
                gap_covered = chunk[i + 1]["start"] - w["start"]
            else:
                gap_covered = w["end"] - w["start"]
            dur_cs = max(1, int(round(gap_covered * 100)))

            is_energy = re.sub(r"[^\w]", "", clean).lower() in ENERGY_WORDS
            if is_energy:
                parts.append(
                    f"{{\\kf{dur_cs}}}{{\\1c&H000000FF&}}{clean}{{\\1c&HFFFFFF&}} "
                )
            else:
                parts.append(f"{{\\kf{dur_cs}}}{clean} ")

        if not parts:
            continue

        text = "".join(parts).rstrip()
        pop = "{\\an2\\fscx110\\fscy110\\t(0,100,\\fscx100\\fscy100)}"
        full_text = pop + text

        events.append(
            f"Dialogue: 0,{ass_ts(adj_start)},{ass_ts(adj_end)},"
            f"Default,,0,0,0,,{full_text}"
        )

    return events


def create_ass_file(
    words: List[Dict],
    out_path: Path,
    time_offset: float = 0.0,
    speed_map: Optional[List] = None,
) -> bool:
    """Write the full ASS file. Returns True on success."""
    try:
        events = build_ass_captions(words, time_offset, speed_map or [])
        content = ASS_HEADER + "\n".join(events) + "\n"
        out_path.write_text(content, encoding="utf-8")
        return True
    except Exception as e:
        print(f"[caption_gen] Error writing ASS: {e}")
        return False
