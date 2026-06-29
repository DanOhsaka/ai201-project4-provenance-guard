"""Signal 2: Stylometric heuristics (pure Python)."""

import re
import string


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[.!?]+", text)
    return [s.strip() for s in parts if s.strip()]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z']+", text.lower())


def analyze_stylometry(text: str) -> dict:
    """
    Compute stylometric AI-likelihood score.

    Returns dict with score (0-1, higher = more AI-like) and component metrics.
    """
    sentences = _split_sentences(text)
    words = _tokenize(text)

    if not words:
        return {"score": 0.5, "sentence_variance": 0, "ttr": 0, "punctuation_density": 0}

    # Sentence length variance — low variance suggests AI uniformity
    if len(sentences) > 1:
        lengths = [len(_tokenize(s)) for s in sentences]
        avg = sum(lengths) / len(lengths)
        variance = sum((l - avg) ** 2 for l in lengths) / len(lengths)
    else:
        variance = 0.0
    variance_score = max(0.0, 1.0 - min(variance / 40.0, 1.0))

    # Type-token ratio — AI often sits in a narrow mid-range
    ttr = len(set(words)) / len(words)
    ttr_score = max(0.0, 1.0 - abs(ttr - 0.55) * 3.0)

    # Punctuation density
    punct_chars = sum(1 for c in text if c in string.punctuation)
    punct_density = punct_chars / max(len(text), 1)
    punct_score = max(0.0, 1.0 - min(abs(punct_density - 0.035) * 15.0, 1.0))

    # Formal transition words at sentence starts — common in AI prose
    transition_words = {
        "furthermore", "additionally", "moreover", "however", "therefore",
        "consequently", "nevertheless", "ultimately", "importantly",
    }
    transition_hits = sum(
        1 for s in sentences if _tokenize(s)[:1] and _tokenize(s)[0] in transition_words
    )
    transition_score = min(transition_hits / max(len(sentences), 1), 1.0)

    # Contractions — casual human writing uses them more
    contractions = sum(1 for w in words if "'" in w)
    contraction_score = max(0.0, 1.0 - contractions / 2.0)

    # First-person pronouns — common in human writing, rare in generic AI output
    first_person = sum(1 for w in words if w in {"i", "me", "my", "we", "our", "us"})
    first_person_score = max(0.0, 1.0 - first_person / 2.0)

    # Hedging / boilerplate phrases common in AI output
    boilerplate_patterns = [
        r"\bit is important\b",
        r"\bit is equally\b",
        r"\bhas been extensively\b",
        r"\bthere are genuine tradeoffs\b",
        r"\bstudies show\b",
    ]
    boilerplate_hits = sum(
        1 for p in boilerplate_patterns if re.search(p, text, re.IGNORECASE)
    )
    boilerplate_score = min(boilerplate_hits / 2.0, 1.0)

    score = (
        0.20 * variance_score
        + 0.15 * ttr_score
        + 0.10 * punct_score
        + 0.20 * transition_score
        + 0.10 * contraction_score
        + 0.10 * first_person_score
        + 0.15 * boilerplate_score
    )
    score = round(max(0.0, min(1.0, score)), 2)

    return {
        "score": score,
        "sentence_variance": round(variance, 2),
        "ttr": round(ttr, 3),
        "punctuation_density": round(punct_density, 4),
        "transition_hits": transition_hits,
    }
