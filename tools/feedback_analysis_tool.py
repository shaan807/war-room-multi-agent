import re
from collections import Counter
from typing import Any, Dict, List, Tuple

from config_loader import load_config

LEXICON = load_config("feedback_lexicon.json")
POSITIVE_WORDS: Dict[str, float] = LEXICON["positive_words"]
NEGATIVE_WORDS: Dict[str, float] = LEXICON["negative_words"]
NEGATION_WORDS: List[str] = LEXICON["negation_words"]
INTENSIFIERS: Dict[str, float] = LEXICON["intensifiers"]

_NEGATION_WINDOW = 3  # words before a sentiment word to check for negation


def _tokenize(text: str) -> List[str]:
    return re.findall(r"\b\w+(?:'\w+)?\b", text.lower())


def _score_entry(tokens: List[str]) -> float:
    """Return a raw sentiment score for one feedback entry.

    Positive scores are good; negative scores are bad.
    Negation within a 3-word window flips polarity.
    Intensifiers within a 3-word window amplify the weight.
    """
    score = 0.0

    for i, token in enumerate(tokens):
        pos_w = POSITIVE_WORDS.get(token)
        neg_w = NEGATIVE_WORDS.get(token)
        if pos_w is None and neg_w is None:
            continue
        weight = pos_w if pos_w is not None else neg_w

        # Check for negation in the preceding window
        window_start = max(0, i - _NEGATION_WINDOW)
        preceding = tokens[window_start:i]
        if any(neg in preceding for neg in NEGATION_WORDS):
            weight = -weight

        # Check for intensifier in the preceding window
        for intensifier, multiplier in INTENSIFIERS.items():
            if intensifier in preceding:
                weight *= multiplier
                break

        score += weight

    return score


def _normalize_score(raw: float, entry_length: int) -> float:
    """Normalize raw score to 0–1 range (0.5 = neutral)."""
    if entry_length == 0:
        return 0.5
    # Clamp to [-entry_length, +entry_length] then map to [0, 1]
    clamped = max(-float(entry_length), min(float(entry_length), raw))
    return round((clamped / entry_length + 1.0) / 2.0, 4)


def _classify(normalized: float) -> str:
    if normalized >= 0.58:
        return "positive"
    if normalized <= 0.42:
        return "negative"
    return "neutral"


def _detect_issues(token_set: set, issue_set: set) -> bool:
    return bool(issue_set.intersection(token_set))


_ISSUE_PATTERNS: Dict[str, set] = {
    "stability": {"crash", "crashed", "crashes", "error", "freeze", "freezes", "frozen",
                  "broken", "corrupt", "outage", "down", "unresponsive", "stuck"},
    "performance": {"slow", "sluggish", "latency", "loading", "laggy", "timeout",
                    "delayed", "buffering", "lag", "wait", "waiting"},
    "payments": {"payment", "checkout", "billing", "charged", "overcharged", "refund",
                 "declined", "rejected", "transaction", "card", "invoice"},
    "ux_clarity": {"confusing", "confusion", "unclear", "hard", "difficult", "complex",
                   "cluttered", "unintuitive", "lost", "find", "navigate", "navigation"},
}


def analyze_feedback(entries: List[str]) -> Dict[str, Any]:
    sentiment_counts: Dict[str, int] = {"positive": 0, "neutral": 0, "negative": 0}
    # Use sets per issue to deduplicate per user (each entry = one user)
    issue_unique: Dict[str, set] = {k: set() for k in _ISSUE_PATTERNS}
    scores: List[float] = []

    for idx, text in enumerate(entries):
        tokens = _tokenize(text)
        raw = _score_entry(tokens)
        normalized = _normalize_score(raw, max(len(tokens), 1))
        scores.append(normalized)
        label = _classify(normalized)
        sentiment_counts[label] += 1

        for issue_name, keywords in _ISSUE_PATTERNS.items():
            if _detect_issues(set(tokens), keywords):
                issue_unique[issue_name].add(idx)

    total = len(entries) if entries else 1
    negative_ratio = round(sentiment_counts["negative"] / total, 4)
    avg_score = round(sum(scores) / total, 4) if scores else 0.5

    # Build top_issues as list of (name, unique_count) sorted desc
    issue_counts: Counter[str] = Counter({k: len(v) for k, v in issue_unique.items()})
    top_issues: List[Tuple[str, int]] = issue_counts.most_common(4)

    return {
        "sentiment_counts": sentiment_counts,
        "negative_ratio": negative_ratio,
        "avg_sentiment_score": avg_score,
        "sentiment_distribution": {
            "positive_pct": round(sentiment_counts["positive"] / total, 4),
            "neutral_pct": round(sentiment_counts["neutral"] / total, 4),
            "negative_pct": round(negative_ratio, 4),
        },
        "top_issues": top_issues,
    }
