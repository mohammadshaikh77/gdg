"""
Viral clip scorer — sliding-window approach.

Signals (weights):
  1. Hook score       0.30  — strong opener in first 8 s
  2. Energy density   0.25  — energy word density
  3. Story peak       0.20  — dramatic turning points
  4. Strong ending    0.15  — satisfying close in last 8 s
  5. Speech pace      0.10  — 2.5–4.0 wps

Penalty: > 15 % filler words → score × 0.5
"""

import re
import subprocess
from typing import Dict, List, Optional, Tuple

# ─────────────────────────────────────────────────────────────────────────────
# Phrase / word lists
# ─────────────────────────────────────────────────────────────────────────────

HOOK_PHRASES = [
    "nobody knows", "most people don't", "most people dont",
    "the truth is", "here's why", "heres why",
    "this changed everything",
    "you won't believe", "you wont believe",
    "turns out", "plot twist", "let me tell you", "wait for it",
    "the secret", "they don't want you to know", "they dont want you to know",
    "i can't believe", "i cant believe", "exposed", "revealed",
]

ENERGY_WORDS = {
    "crazy", "insane", "unbelievable", "shocking", "secret", "never",
    "always", "actually", "biggest", "worst", "best", "finally", "suddenly",
    "nobody", "truth", "lie", "exposed", "wrong", "dangerous", "illegal",
    "banned", "hidden", "real", "fake", "scam", "arrested", "died", "killed",
    "lost", "won", "destroyed", "changed", "ruined", "saved",
}

STORY_PEAK_PHRASES = [
    "and then", "suddenly", "but then", "out of nowhere",
    "that's when", "thats when", "everything changed",
    "i realized", "i realised", "i discovered",
    "turns out", "plot twist", "the twist",
]

STRONG_ENDING_PHRASES = [
    "and that's why", "and thats why", "moral of the story",
    "what i learned", "what i learnt", "this is why",
    "changed my life", "to this day", "in the end",
    "and it worked", "never forget",
]

FILLER_WORDS = {
    "um", "uh", "like", "basically", "kinda", "sorta",
}
FILLER_PHRASES = ["you know", "i mean", "kind of", "sort of"]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _words_in_range(words: List[Dict], t0: float, t1: float) -> List[Dict]:
    return [w for w in words if w["start"] >= t0 and w["end"] <= t1]


def _text_of(words: List[Dict]) -> str:
    return " ".join(w["word"] for w in words)


# ─────────────────────────────────────────────────────────────────────────────
# Five signals
# ─────────────────────────────────────────────────────────────────────────────

def _signal_hook(words: List[Dict], win_start: float) -> Tuple[float, List[str]]:
    head = _words_in_range(words, win_start, win_start + 8.0)
    txt = _text_of(head).lower()
    fired: List[str] = []
    score = 0.0
    for phrase in HOOK_PHRASES:
        if phrase in txt:
            score = 1.0
            fired.append(f"hook phrase \"{phrase}\"")
            break
    if "?" in txt:
        if score < 0.7:
            score = 0.7
        fired.append("opens with question")
    return score, fired


def _signal_energy(words: List[Dict]) -> Tuple[float, List[str]]:
    if not words:
        return 0.0, []
    clean = [w["word"].lower().strip(".,!?\"'") for w in words]
    count = sum(1 for t in clean if t in ENERGY_WORDS)
    density = count / len(words)
    score = min(1.0, density / 0.10)
    fired = [f"{count} energy words ({density * 100:.1f}% density)"] if count else []
    return score, fired


def _signal_story(words: List[Dict]) -> Tuple[float, List[str]]:
    txt = _text_of(words).lower()
    matches = [p for p in STORY_PEAK_PHRASES if p in txt]
    score = min(1.0, len(matches) / 3.0)
    fired = [f"story peaks: {', '.join(matches[:3])}"] if matches else []
    return score, fired


def _signal_ending(words: List[Dict], win_end: float) -> Tuple[float, List[str]]:
    tail = _words_in_range(words, win_end - 8.0, win_end)
    txt = _text_of(tail).lower()
    for phrase in STRONG_ENDING_PHRASES:
        if phrase in txt:
            return 1.0, [f"strong ending \"{phrase}\""]
    return 0.0, []


def _signal_pace(words: List[Dict], duration: float) -> Tuple[float, List[str]]:
    if duration <= 0 or not words:
        return 0.0, []
    wps = len(words) / duration
    if 2.5 <= wps <= 4.0:
        score = 1.0
    elif wps < 2.5:
        score = max(0.0, wps / 2.5)
    else:
        score = max(0.0, 1.0 - (wps - 4.0) / 4.0)
    return score, [f"{wps:.1f} wps"]


def _filler_penalty(words: List[Dict]) -> float:
    if not words:
        return 1.0
    txt = _text_of(words).lower()
    clean = [w["word"].lower().strip(".,!?\"'") for w in words]
    filler_count = sum(1 for t in clean if t in FILLER_WORDS)
    for ph in FILLER_PHRASES:
        filler_count += txt.count(ph)
    ratio = filler_count / max(1, len(words))
    return 0.5 if ratio > 0.15 else 1.0


# ─────────────────────────────────────────────────────────────────────────────
# Hook sentence extractor
# ─────────────────────────────────────────────────────────────────────────────

def _extract_hook_sentence(text: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    if not sentences:
        return text[:120]
    best, best_score = sentences[0], -1
    for sent in sentences:
        sl = sent.lower()
        s = sum(3 for p in HOOK_PHRASES if p in sl)
        s += sum(1 for ew in ENERGY_WORDS if re.search(r"\b" + re.escape(ew) + r"\b", sl))
        s += 2 if "?" in sent else 0
        if s > best_score:
            best_score, best = s, sent
    return best.strip()[:160]


# ─────────────────────────────────────────────────────────────────────────────
# Score-reason string for UI
# ─────────────────────────────────────────────────────────────────────────────

def _score_reason(c: Dict) -> str:
    sig = c["signals"]
    parts: List[str] = []
    if sig["hook"] > 0.5:
        parts.append("strong hook")
    energy_fired = [f for f in c["fired"] if "energy words" in f]
    if energy_fired:
        parts.append(energy_fired[0].split("(")[0].strip())
    if sig["story"] > 0.3:
        parts.append("story peak")
    if sig["ending"] > 0.5:
        parts.append("strong ending")
    if sig["pace"] >= 0.8:
        parts.append("good pace")
    if sig["penalty"] < 1.0:
        parts.append("filler penalty")
    reason = " + ".join(parts) if parts else "best available window"
    return f"Score: {int(c['score'] * 100)}% — {reason}"


# ─────────────────────────────────────────────────────────────────────────────
# Fallback
# ─────────────────────────────────────────────────────────────────────────────

def _fallback_clips(video_path: Optional[str], total_dur: float, num_clips: int) -> List[Tuple]:
    clips: List[Dict] = []
    if video_path:
        try:
            result = subprocess.run(
                ["ffmpeg", "-i", video_path,
                 "-af", "silencedetect=noise=-35dB:duration=0.5",
                 "-f", "null", "-"],
                capture_output=True, text=True, timeout=120,
            )
            starts, ends = [0.0], []
            for line in result.stderr.split("\n"):
                ms = re.search(r"silence_start:\s*([\d.]+)", line)
                if ms:
                    ends.append(float(ms.group(1)))
                me = re.search(r"silence_end:\s*([\d.]+)", line)
                if me:
                    starts.append(float(me.group(1)))
            ends.append(total_dur)
            speech = [(s, min(e, s + 55), e - s)
                      for s, e in zip(starts, ends) if e - s > 5.0]
            speech.sort(key=lambda x: x[2], reverse=True)
            for s, e, _ in speech[:num_clips]:
                clips.append({
                    "start": s, "end": e, "score": 0.0,
                    "text": f"Speech {s:.0f}s–{e:.0f}s",
                    "hook_sentence": "",
                    "fired": [],
                    "signals": {"hook": 0, "energy": 0, "story": 0,
                                "ending": 0, "pace": 0, "penalty": 1.0},
                    "score_reason": "fallback: silence detection",
                })
            clips.sort(key=lambda x: x["start"])
        except Exception:
            pass

    if not clips:
        seg = min(45.0, total_dur / max(1, num_clips))
        for i in range(min(num_clips, int(total_dur // seg))):
            s = i * seg
            clips.append({
                "start": s, "end": s + seg, "score": 0.0,
                "text": f"Segment {i + 1}",
                "hook_sentence": "",
                "fired": [],
                "signals": {"hook": 0, "energy": 0, "story": 0,
                            "ending": 0, "pace": 0, "penalty": 1.0},
                "score_reason": "fallback: equal segments",
            })

    return [
        (c["start"], c["end"], c["score"], c["text"],
         c["hook_sentence"], c["score_reason"])
        for c in clips[:num_clips]
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def detect_viral_moments(
    segments,
    all_words: Optional[List[Dict]] = None,
    min_duration: float = 40.0,
    max_duration: float = 58.0,
    step: float = 5.0,
    num_clips: int = 3,
    video_path: Optional[str] = None,
) -> List[Tuple[float, float, float, str, str, str]]:
    """
    Returns list of (start, end, score, text, hook_sentence, score_reason)
    sorted by start time.
    """
    segments_list = list(segments)
    words: List[Dict] = list(all_words or [])

    if not words and segments_list:
        for seg in segments_list:
            if hasattr(seg, "words") and seg.words:
                for w in seg.words:
                    words.append({"start": w.start, "end": w.end, "word": w.word})

    total_dur = max(
        (segments_list[-1].end if segments_list else 0.0),
        (words[-1]["end"] if words else 0.0),
    )

    if not words or total_dur < min_duration:
        return _fallback_clips(video_path, total_dur, num_clips)

    # ── Sliding-window scoring ────────────────────────────────────────────────
    candidates: List[Dict] = []
    win_start = 0.0

    while win_start + min_duration <= total_dur:
        # Try preferred durations at this position
        for target_dur in (45, 50, 55, 40, 58):
            win_end = min(win_start + target_dur, total_dur)
            actual_dur = win_end - win_start
            if actual_dur < min_duration or actual_dur > max_duration:
                continue

            win_words = _words_in_range(words, win_start, win_end)
            if not win_words:
                break

            s1, f1 = _signal_hook(win_words, win_start)
            s2, f2 = _signal_energy(win_words)
            s3, f3 = _signal_story(win_words)
            s4, f4 = _signal_ending(win_words, win_end)
            s5, f5 = _signal_pace(win_words, actual_dur)
            pen = _filler_penalty(win_words)

            raw = s1 * 0.30 + s2 * 0.25 + s3 * 0.20 + s4 * 0.15 + s5 * 0.10
            final = raw * pen

            fired = f1 + f2 + f3 + f4 + f5
            if pen < 1.0:
                fired.append("filler penalty ×0.5")

            win_text = _text_of(win_words)
            c = {
                "start": win_start,
                "end": win_end,
                "score": final,
                "text": win_text,
                "hook_sentence": _extract_hook_sentence(win_text),
                "fired": fired,
                "signals": {
                    "hook": round(s1, 3),
                    "energy": round(s2, 3),
                    "story": round(s3, 3),
                    "ending": round(s4, 3),
                    "pace": round(s5, 3),
                    "penalty": pen,
                },
            }
            c["score_reason"] = _score_reason(c)
            candidates.append(c)
            break  # one window per step position

        win_start += step

    if not candidates:
        return _fallback_clips(video_path, total_dur, num_clips)

    candidates.sort(key=lambda x: x["score"], reverse=True)

    # ── Greedy selection (>30 % overlap = skip) ───────────────────────────────
    selected: List[Dict] = []
    for c in candidates:
        ok = True
        for s in selected:
            ov_start = max(c["start"], s["start"])
            ov_end = min(c["end"], s["end"])
            ov_dur = max(0.0, ov_end - ov_start)
            min_len = min(c["end"] - c["start"], s["end"] - s["start"])
            if ov_dur / max(min_len, 1) > 0.30:
                ok = False
                break
        if ok:
            selected.append(c)
            if len(selected) >= num_clips:
                break

    if not selected:
        selected = candidates[:num_clips]

    # ── Debug report ──────────────────────────────────────────────────────────
    print("\n" + "═" * 64)
    print(f"[ClipForge] {len(candidates)} windows scored  →  {len(selected)} clips selected")
    print("═" * 64)
    for i, c in enumerate(selected):
        sig = c["signals"]
        print(
            f"\nClip {i + 1}: {c['start']:.1f}s → {c['end']:.1f}s  |  "
            f"Score: {int(c['score'] * 100)}%"
        )
        print(
            f"  Hook {sig['hook']:.2f}  Energy {sig['energy']:.2f}  "
            f"Story {sig['story']:.2f}  Ending {sig['ending']:.2f}  "
            f"Pace {sig['pace']:.2f}  Penalty ×{sig['penalty']}"
        )
        print(f"  Signals: {', '.join(c['fired']) or 'none'}")
        print(f"  Hook sentence: \"{c['hook_sentence'][:80]}\"")
    print("═" * 64 + "\n")

    # Sort chronologically and return as 6-tuples
    selected.sort(key=lambda x: x["start"])
    return [
        (c["start"], c["end"], c["score"], c["text"],
         c["hook_sentence"], c["score_reason"])
        for c in selected
    ]
