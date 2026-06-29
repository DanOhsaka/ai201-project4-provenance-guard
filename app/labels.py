"""Transparency label generation."""

from app.scoring import AI_THRESHOLD, HUMAN_THRESHOLD

LABEL_LIKELY_AI = (
    "Likely AI-Generated — Our analysis indicates this content was probably created "
    "with AI assistance. We are fairly confident in this assessment. If you wrote this "
    "yourself, you can submit an appeal for human review."
)

LABEL_LIKELY_HUMAN = (
    "Likely Human-Written — Our analysis indicates this content was probably written "
    "by a person without significant AI assistance. We are fairly confident in this "
    "assessment."
)

LABEL_UNCERTAIN = (
    "Attribution Unclear — We could not confidently determine how this content was "
    "created. This is not an accusation — many writing styles, including formal or "
    "edited prose, fall in this range. Creators may submit an appeal if they believe "
    "they were misclassified."
)


def generate_label(confidence: float) -> str:
    """Return the transparency label text for a given confidence score."""
    if confidence >= AI_THRESHOLD:
        return LABEL_LIKELY_AI
    if confidence <= HUMAN_THRESHOLD:
        return LABEL_LIKELY_HUMAN
    return LABEL_UNCERTAIN
