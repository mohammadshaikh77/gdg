import re
from typing import List, Tuple, Any

EMOTION_KEYWORDS = [
    "amazing", "incredible", "unbelievable", "insane", "crazy", "shocking",
    "stunning", "extraordinary", "legendary", "epic", "never", "always", "ever",
    "worst", "best", "greatest", "absolutely", "literally", "honestly",
    "mind-blowing", "game-changer", "life-changing", "revolutionary", "terrifying",
    "disgusting", "beautiful", "perfect", "horrible", "disaster", "secret",
    "truth", "actually", "suddenly", "finally", "wait", "seriously", "honestly",
    "impossible", "genius", "brilliant", "devastating", "powerful", "crucial",
]

HOOK_PATTERNS = [
    r"did you know",
    r"the reason why",
    r"most people",
    r"nobody (knows|talks|realizes|tells)",
    r"the truth (about|is)",
    r"you need to",
    r"the problem is",
    r"what if",
    r"here'?s why",
    r"this is why",
    r"that'?s why",
    r"the (biggest|real|main|key|only|number one)",
    r"stop (doing|using|saying|thinking)",
    r"i (never|always|can'?t believe)",
    r"you (won'?t|can'?t|don'?t)",
    r"wait (what|no|really|a minute)",
    r"imagine (if|that|this)",
    r"here'?s the thing",
    r"let me (tell|show|explain)",
    r"this changed",
    r"plot twist",
    r"breaking (news|down)",
]


def score_text(text: str) -> float:
    text_lower = text.lower()
    score = 0.0

    for keyword in EMOTION_KEYWORDS:
        if keyword in text_lower:
            score += 2.5

    for pattern in HOOK_PATTERNS:
        if re.search(pattern, text_lower):
            score += 5.0

    score += text.count("?") * 3.0
    score += text.count("!") * 2.5

    words = len(text.split())
    score += min(words / 8.0, 6.0)

    return score


def detect_viral_moments(
    segments,
    min_duration: float = 28.0,
    max_duration: float = 62.0,
    num_clips: int = 4,
) -> List[Tuple[float, float, float, str]]:
    """
    Detect viral moments from transcript segments.
    Returns list of (start, end, score, text) tuples sorted by start time.
    """
    segments_list = list(segments)
    if not segments_list:
        return []

    total_duration = segments_list[-1].end if segments_list else 0

    scored_segs = []
    for seg in segments_list:
        s = score_text(seg.text)
        scored_segs.append((seg.start, seg.end, s, seg.text))

    candidate_windows: List[Tuple[float, float, float, str]] = []

    for i in range(len(scored_segs)):
        win_start = scored_segs[i][0]
        win_end = win_start
        win_text = ""
        win_score = 0.0

        for j in range(i, len(scored_segs)):
            seg_start, seg_end, seg_score, seg_text = scored_segs[j]
            win_end = seg_end
            win_text += " " + seg_text
            win_score += seg_score

            duration = win_end - win_start
            if duration >= min_duration:
                if duration <= max_duration:
                    candidate_windows.append(
                        (win_start, win_end, win_score / max(duration, 1), win_text.strip())
                    )
                else:
                    break

    if not candidate_windows:
        if total_duration >= min_duration:
            part_dur = min(45.0, total_duration / max(1, num_clips))
            result = []
            for i in range(min(num_clips, int(total_duration // part_dur))):
                s = i * part_dur
                e = min(s + part_dur, total_duration)
                result.append((s, e, 0.0, f"Segment {i+1}"))
            return result[:num_clips]
        return []

    candidate_windows.sort(key=lambda x: x[2], reverse=True)

    selected: List[Tuple[float, float, float, str]] = []
    for window in candidate_windows:
        start, end, score, text = window
        overlap = any(start < sel_end and end > sel_start for sel_start, sel_end, _, _ in selected)
        if not overlap:
            selected.append(window)
            if len(selected) >= num_clips:
                break

    selected.sort(key=lambda x: x[0])
    return selected
