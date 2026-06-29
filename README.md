# Provenance Guard

A backend API that classifies submitted creative text as likely human-written, likely AI-generated, or uncertain — with confidence scoring, transparency labels, appeals workflow, rate limiting, and structured audit logging.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
cp .env.example .env            # add your GROQ_API_KEY
python run.py
```

Server runs at `http://127.0.0.1:5000`.

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/submit` | POST | Submit text for attribution analysis |
| `/appeal` | POST | Contest a classification |
| `/log` | GET | View structured audit log entries |
| `/health` | GET | Health check |

**Submit example:**

```bash
curl -s -X POST http://localhost:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your creative text here...", "creator_id": "user-123"}'
```

---

## Architecture Overview

When a creator submits text via `POST /submit`, the request passes through this pipeline:

1. **Flask API** validates `text` and `creator_id`, applies rate limiting.
2. **Signal 1 (LLM via Groq)** assesses semantic/stylistic AI-likelihood holistically → `llm_score`.
3. **Signal 2 (Stylometry)** computes structural statistics (sentence variance, TTR, punctuation, transitions) → `stylometry_score`.
4. **Confidence Scorer** combines both scores with asymmetric disagreement dampening → `confidence` (0.0–1.0).
5. **Label Generator** maps confidence to one of three transparency label texts.
6. **SQLite Storage** persists the classification and appends a structured audit log entry.
7. **JSON Response** returns `content_id`, `attribution`, `confidence`, `label`, and individual signal scores.

If a creator disagrees, `POST /appeal` looks up the original decision by `content_id`, updates status to `under_review`, and logs the appeal reasoning alongside the original classification.

See `planning.md` for the full architecture diagram and design rationale.

---

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**What it measures:** Whether the text reads like typical AI-generated prose — formulaic transitions, hedging language, uniform tone, generic phrasing.

**Why I chose it:** LLMs are strong at holistic semantic analysis. They catch patterns like "It is important to note" and "Furthermore" that signal templated output, even when the text is grammatically polished.

**What it misses:** Heavily edited human writing, non-native formal English, and very short texts where there isn't enough context for reliable assessment. When no Groq API key is configured, a phrase-based heuristic fallback is used instead.

**Output:** `llm_score` float 0.0–1.0 (higher = more AI-like).

### Signal 2: Stylometric Heuristics (Pure Python)

**What it measures:** Three structural properties:
- **Sentence length variance** — AI text tends toward uniform sentence lengths
- **Type-token ratio** — vocabulary diversity; AI often sits in a narrow mid-range
- **Punctuation density** — AI tends toward regular, predictable punctuation patterns
- **Transition/boilerplate density** — formal connectors at sentence starts, hedging phrases

**Why I chose it:** Structural statistics are independent of semantic understanding. A text can sound human to an LLM but have the mechanical uniformity of AI output (or vice versa). Combining both signals is more robust than either alone.

**What it misses:** Deliberately minimalist poetry, academic/legal writing with consistent formal structure, and texts with unusual formatting.

**Output:** `stylometry_score` float 0.0–1.0 (higher = more AI-like).

---

## Confidence Scoring

**Combination formula:**

```
base = (0.60 × llm_score) + (0.40 × stylometry_score)
```

**Asymmetric disagreement dampening:** When the LLM scores high-AI (≥ 0.60) but stylometry strongly disagrees (< 0.35), the combined score is pulled down toward uncertain. This reflects the platform priority: false positives (labeling human work as AI) are worse than false negatives. When both signals moderately agree, no dampening is applied.

**Thresholds:**

| Confidence | Attribution | Label |
|-----------|-------------|-------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.36 – 0.74 | `uncertain` | Uncertain |
| ≤ 0.35 | `likely_human` | High-confidence human |

A score of 0.51 and 0.95 produce different labels — the wide uncertain band (0.36–0.74) prevents binary flip-at-0.5 behavior.

### Validation: Two Example Submissions

**High-confidence AI (confidence 0.77):**

```json
{
  "attribution": "likely_ai",
  "confidence": 0.77,
  "llm_score": 0.92,
  "stylometry_score": 0.54,
  "label": "Likely AI-Generated — Our analysis indicates this content was probably created with AI assistance..."
}
```

Text: *"Artificial intelligence represents a transformative paradigm shift... Furthermore, stakeholders across various sectors must collaborate..."*

**Lower-confidence / uncertain (confidence 0.37):**

```json
{
  "attribution": "uncertain",
  "confidence": 0.37,
  "llm_score": 0.50,
  "stylometry_score": 0.17,
  "label": "Attribution Unclear — We could not confidently determine how this content was created..."
}
```

Text: *"ok so i finally tried that new ramen place downtown and honestly? underwhelming..."*

The 0.40-point gap between these scores maps to different attribution categories and different user-facing labels, demonstrating meaningful score variation.

Running `python test_scoring.py` with the four milestone sample texts also confirms all three label categories are reachable: `likely_ai` (0.77), `uncertain` (0.43–0.46 for borderline cases), and `likely_human` (0.29 for casual human writing).

---

## Transparency Labels

Exact text displayed for each variant:

### High-Confidence AI (confidence ≥ 0.75)

> **Likely AI-Generated** — Our analysis indicates this content was probably created with AI assistance. We are fairly confident in this assessment. If you wrote this yourself, you can submit an appeal for human review.

### High-Confidence Human (confidence ≤ 0.35)

> **Likely Human-Written** — Our analysis indicates this content was probably written by a person without significant AI assistance. We are fairly confident in this assessment.

### Uncertain (confidence 0.36 – 0.74)

> **Attribution Unclear** — We could not confidently determine how this content was created. This is not an accusation — many writing styles, including formal or edited prose, fall in this range. Creators may submit an appeal if they believe they were misclassified.

| Variant | Confidence Range | Key Message |
|---------|-----------------|-------------|
| High-confidence AI | ≥ 0.75 | Probably AI; appeal available |
| High-confidence human | ≤ 0.35 | Probably human-written |
| Uncertain | 0.36 – 0.74 | Cannot determine; not an accusation |

---

## Rate Limiting

**Configuration:** `10 per minute; 100 per day` on `POST /submit` (Flask-Limiter, in-memory storage).

**Reasoning:**
- **10/minute:** A writer submitting their own work might paste 2–3 drafts in quick succession during an editing session. Ten per minute allows that workflow while blocking automated flooding (a script sending hundreds of requests).
- **100/day:** Covers a prolific creator posting multiple pieces daily with room for re-submissions, while preventing sustained API abuse or cost exhaustion on the Groq backend.

**Rate limit test evidence** (12 rapid requests in a fresh per-minute window):

```
200
200
200
200
200
200
200
200
200
200
429
429
```

Requests beyond the per-minute limit return HTTP 429.

---

## Appeals Workflow

Creators contest a classification via `POST /appeal`:

```json
{
  "content_id": "<from /submit response>",
  "creator_reasoning": "I wrote this myself from personal experience."
}
```

The system:
1. Validates the `content_id` exists
2. Updates status from `classified` → `under_review`
3. Logs the appeal with original attribution, confidence, both signal scores, and creator reasoning
4. Returns confirmation

No automated re-classification — appeals are queued for human review.

---

## Audit Log

Every classification and appeal is logged as structured JSON in SQLite. View via `GET /log`.

**Sample entries** (from live testing):

```json
{
  "entries": [
    {
      "event_type": "classification",
      "content_id": "e369c743-2587-4579-b7f5-1e4c227b5db3",
      "creator_id": "test-user-1",
      "timestamp": "2026-06-29T04:07:30.258913+00:00",
      "attribution": "likely_ai",
      "confidence": 0.77,
      "llm_score": 0.92,
      "stylometry_score": 0.54,
      "status": "classified"
    },
    {
      "event_type": "classification",
      "content_id": "f19dbeed-55e4-43a8-ab6d-e59964613386",
      "creator_id": "test-user-2",
      "timestamp": "2026-06-29T04:07:30.355643+00:00",
      "attribution": "uncertain",
      "confidence": 0.37,
      "llm_score": 0.5,
      "stylometry_score": 0.17,
      "status": "classified"
    },
    {
      "event_type": "appeal",
      "content_id": "f19dbeed-55e4-43a8-ab6d-e59964613386",
      "creator_id": "test-user-2",
      "timestamp": "2026-06-29T04:07:30.395549+00:00",
      "original_attribution": "uncertain",
      "original_confidence": 0.37,
      "llm_score": 0.5,
      "stylometry_score": 0.17,
      "appeal_reasoning": "I wrote this myself from personal experience.",
      "status": "under_review"
    }
  ]
}
```

---

## Known Limitations

**Formal academic or policy writing by humans** is the most likely misclassification scenario. A human economist's paragraph about monetary policy uses consistent sentence structure, field-specific vocabulary, and hedging language — the same structural patterns my stylometric heuristics associate with AI output. The LLM signal may also flag it as AI-polished. These texts often land in the uncertain band (0.45–0.65) rather than receiving a high-confidence AI label, but the system still cannot reliably confirm human authorship. The appeals workflow exists specifically for this case.

---

## Spec Reflection

**How the spec helped:** The requirement to design three label variants *before* writing code forced me to think about what a 0.62 confidence score means to a non-technical reader. That upfront label design directly shaped my decision to use a wide uncertain band (0.36–0.74) rather than a binary threshold at 0.5.

**Where implementation diverged:** The spec's disagreement dampening description suggested pulling all conflicting scores toward 0.50 symmetrically. In practice, this over-penalized clearly AI-generated text where stylometry was moderate (0.54) but the LLM was very confident (0.92). I revised to *asymmetric* dampening that only reduces confidence when stylometry strongly disagrees (< 0.35), preserving false-positive protection without suppressing genuine high-confidence AI detections.

---

## AI Usage

1. **Flask app skeleton and signal functions (Milestones 3–4):** I provided the detection signals section and architecture diagram from `planning.md` and asked for a Flask app with the Groq LLM signal and stylometry heuristics. The AI generated reasonable function signatures and SQLite helpers. I revised the scoring logic to match my spec's asymmetric dampening (the AI initially implemented symmetric pull-toward-0.5) and tuned stylometry weights after testing with the four milestone sample texts.

2. **Label generation and appeal endpoint (Milestone 5):** I provided the transparency label variants and appeals workflow sections and asked for the label mapping function and `/appeal` route. The AI produced correct endpoint structure but used slightly different label wording than my spec. I overrode the label text to match the exact strings defined in `planning.md` and verified all three variants are reachable at the correct confidence thresholds.

---

## Project Structure

```
ai201-project4-provenance-guard/
├── app/
│   ├── app.py              # Flask routes
│   ├── scoring.py          # Confidence combination logic
│   ├── labels.py           # Transparency label text
│   ├── storage.py          # SQLite persistence + audit log
│   └── signals/
│       ├── llm_signal.py   # Groq LLM classification
│       └── stylometry_signal.py  # Structural heuristics
├── planning.md             # Architecture spec (pre-implementation)
├── requirements.txt
├── run.py                  # Entry point
└── test_scoring.py         # Scoring validation script
```
