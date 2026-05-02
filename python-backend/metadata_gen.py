"""
NLTK-based metadata generation.
Produces viral titles, hooks, descriptions, and hashtags from clip transcripts.
"""

from __future__ import annotations
import re
from typing import Tuple

_nltk_ready = False


def _ensure_nltk():
    global _nltk_ready
    if _nltk_ready:
        return
    try:
        import nltk
        for pkg in ["punkt", "averaged_perceptron_tagger", "stopwords", "punkt_tab"]:
            try:
                nltk.download(pkg, quiet=True)
            except Exception:
                pass
        _nltk_ready = True
    except Exception:
        pass


EMOTION_KEYWORDS = {
    "amazing", "incredible", "insane", "crazy", "shocking", "unbelievable",
    "legendary", "epic", "explosive", "devastating", "impossible", "absolutely",
    "literally", "destroyed", "catastrophic", "revolutionary", "brilliant",
    "never", "always", "worst", "best", "greatest", "terrifying", "genius",
    "disaster", "suddenly", "finally", "secret", "truth", "mind", "blowing",
}

FALLBACK_TITLES = [
    "The Moment That Changes Everything 🔥",
    "Nobody Talks About This...",
    "This Is Why Everyone Is Watching",
    "You Need To Hear This",
    "The Truth Finally Revealed 👀",
    "Wait For It... 🤯",
    "This Hit Different",
    "The Part Everyone Replays",
]

FALLBACK_HOOKS = [
    "You won't believe what happens here...",
    "This is the moment everyone's talking about.",
    "Most people miss this — don't be one of them.",
    "The truth nobody wants to say out loud.",
    "This changes everything you thought you knew.",
    "Wait until you see this.",
    "This is the one they keep coming back to.",
    "The clip that started it all.",
]

CTA = "Follow for more! 🔔"
DISCLAIMER = "This content is for entertainment and informational purposes only."
BASE_HASHTAGS = "#shorts #viral #trending #fyp #youtube #reels"


def _sentence_score(sentence: str, word_freq: dict) -> float:
    score = 0.0
    for word in re.findall(r"[a-z]+", sentence.lower()):
        score += word_freq.get(word, 0)
        if word in EMOTION_KEYWORDS:
            score += 4.0
    if "?" in sentence:
        score += 3.0
    if "!" in sentence:
        score += 2.0
    return score


def generate_metadata(text: str, index: int) -> Tuple[str, str, str]:
    """
    Returns (title, hook, description) for a clip.

    Falls back gracefully if NLTK isn't available.
    """
    _ensure_nltk()

    title = FALLBACK_TITLES[index % len(FALLBACK_TITLES)]
    hook = FALLBACK_HOOKS[index % len(FALLBACK_HOOKS)]
    description = f"{hook}\n\n{CTA}\n\n{BASE_HASHTAGS}\n\n{DISCLAIMER}"

    if not text or not text.strip():
        return title, hook, description

    try:
        import nltk
        from nltk.corpus import stopwords

        stop_words = set(stopwords.words("english"))
        sentences = nltk.sent_tokenize(text)

        all_words = re.findall(r"[a-z]+", text.lower())
        word_freq: dict = {}
        for w in all_words:
            if w not in stop_words and len(w) > 2:
                word_freq[w] = word_freq.get(w, 0) + 1

        if sentences:
            scored = [(s, _sentence_score(s, word_freq)) for s in sentences]
            scored.sort(key=lambda x: x[1], reverse=True)

            best_sent = scored[0][0].strip()
            if len(best_sent) > 60:
                best_sent = best_sent[:57].rstrip() + "..."
            title = best_sent + " #Shorts"
            hook = sentences[0].strip() if sentences else hook

        tagged = nltk.pos_tag(nltk.word_tokenize(text))
        keywords = []
        seen: set = set()
        for word, pos in tagged:
            w = word.lower()
            if (
                pos.startswith("NN")
                and w not in stop_words
                and len(w) > 3
                and w.isalpha()
                and w not in seen
            ):
                seen.add(w)
                keywords.append(w)
            if len(keywords) >= 10:
                break

        extra_tags = " ".join(f"#{kw}" for kw in keywords[:6])
        full_tags = f"{extra_tags} {BASE_HASHTAGS}".strip()
        description = f"{hook}\n\n{CTA}\n\n{full_tags}\n\n{DISCLAIMER}"

    except Exception as e:
        print(f"[metadata_gen] NLTK error (using fallback): {e}")

    return title, hook, description
