"""Signal 1: LLM-based classification via Groq API."""

import json
import os
import re

from groq import Groq

MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = (
    "You are an expert at distinguishing AI-generated text from human-written text. "
    "Analyze the given text and assess how likely it was produced by an AI language model "
    "versus written by a human. Consider: formulaic transitions, hedging language, uniform "
    "tone, generic phrasing, and lack of personal idiosyncrasy. "
    "Respond ONLY with valid JSON in this exact format: "
    '{"ai_likelihood": <float 0.0-1.0>, "reasoning": "<brief explanation>"}'
)


def _heuristic_fallback(text: str) -> float:
    """Offline fallback when Groq API is unavailable."""
    ai_phrases = [
        r"\bit is important to note\b",
        r"\bfurthermore\b",
        r"\bin conclusion\b",
        r"\badditionally\b",
        r"\bparadigm\b",
        r"\bleverage\b",
        r"\brobust\b",
        r"\bcomprehensive\b",
        r"\bmultifaceted\b",
        r"\bit is worth noting\b",
        r"\bon the other hand\b",
        r"\bultimately\b",
        r"\bin today's\b",
        r"\btransformative\b",
        r"\bequally essential\b",
        r"\bstakeholders\b",
        r"\bresponsible deployment\b",
        r"\bethical implications\b",
        r"\bvarious sectors\b",
    ]
    hits = sum(1 for p in ai_phrases if re.search(p, text, re.IGNORECASE))
    phrase_score = min(0.55 + hits * 0.08, 0.95)

    words = re.findall(r"[a-zA-Z']+", text.lower())
    contractions = sum(1 for w in words if "'" in w or w in {"dont", "wont", "cant", "im", "ive"})
    contraction_score = max(0.0, 1.0 - contractions / 2.0)

    sentences = re.split(r"[.!?]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    if len(sentences) > 1:
        lengths = [len(s.split()) for s in sentences]
        avg = sum(lengths) / len(lengths)
        variance = sum((l - avg) ** 2 for l in lengths) / len(lengths)
        uniformity_score = max(0.0, 1.0 - variance / 25.0)
    else:
        uniformity_score = 0.5

    score = min(
        0.95, 0.55 * phrase_score + 0.20 * contraction_score + 0.25 * uniformity_score
    )
    if hits >= 5:
        score = max(score, 0.92)
    return round(score, 2)


def analyze_llm(text: str) -> dict:
    """
    Run LLM classification on text.

    Returns dict with ai_likelihood (0-1, higher = more AI-like) and reasoning.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_key_here":
        score = _heuristic_fallback(text)
        return {
            "ai_likelihood": score,
            "reasoning": "Heuristic fallback (no Groq API key configured)",
        }

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Analyze this text:\n\n{text}"},
        ],
        temperature=0.1,
        max_tokens=256,
    )

    raw = response.choices[0].message.content.strip()
    try:
        parsed = json.loads(raw)
        score = float(parsed.get("ai_likelihood", 0.5))
        score = max(0.0, min(1.0, score))
        return {
            "ai_likelihood": round(score, 2),
            "reasoning": parsed.get("reasoning", ""),
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        match = re.search(r"0\.\d+|1\.0|1|0", raw)
        score = float(match.group()) if match else 0.5
        return {
            "ai_likelihood": round(max(0.0, min(1.0, score)), 2),
            "reasoning": raw[:200],
        }
