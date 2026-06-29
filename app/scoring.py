"""Confidence scoring: combine signal outputs into a single score."""

LLM_WEIGHT = 0.60
STYLO_WEIGHT = 0.40
DISAGREEMENT_THRESHOLD = 0.30

AI_THRESHOLD = 0.75
HUMAN_THRESHOLD = 0.35


def combine_scores(llm_score: float, stylometry_score: float) -> float:
    """Combine two signal scores with asymmetric disagreement dampening."""
    base = LLM_WEIGHT * llm_score + STYLO_WEIGHT * stylometry_score

    disagreement = abs(llm_score - stylometry_score)
    if disagreement > DISAGREEMENT_THRESHOLD:
        pull = (disagreement - DISAGREEMENT_THRESHOLD) * 0.5
        # Only dampen when stylometry strongly disagrees with a high-AI LLM score
        if base >= 0.60 and stylometry_score < 0.35 and llm_score > stylometry_score:
            base -= pull
        elif base <= 0.40 and stylometry_score > 0.65 and stylometry_score > llm_score:
            base += pull

    return round(max(0.0, min(1.0, base)), 2)


def attribution_from_confidence(confidence: float) -> str:
    """Map confidence score to attribution category."""
    if confidence >= AI_THRESHOLD:
        return "likely_ai"
    if confidence <= HUMAN_THRESHOLD:
        return "likely_human"
    return "uncertain"
