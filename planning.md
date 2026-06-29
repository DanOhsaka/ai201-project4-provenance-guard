# Provenance Guard — Project Planning

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**What it measures:** Semantic and stylistic coherence holistically — whether the text reads like typical AI-generated prose (balanced structure, hedging phrases, generic transitions, uniform tone).

**Output format:** A float `llm_score` in `[0.0, 1.0]` where higher values mean more likely AI-generated. The model returns JSON with `ai_likelihood` and a brief `reasoning` string.

**Why it differs between human and AI:** LLM-generated text tends toward polished, evenly paced paragraphs with formulaic connectors ("Furthermore," "It is important to note," "In conclusion"). Human writing — especially casual posts — is messier, more idiosyncratic, and context-specific.

**Blind spots:**
- Heavily edited human writing that was professionally copy-edited can look "AI-polished."
- Non-native English speakers writing formally may trigger false AI signals.
- Short texts (< 50 words) give the model too little context.

**Weight in combined score:** 60%

---

### Signal 2: Stylometric Heuristics (Pure Python)

**What it measures:** Three structural statistics:
1. **Sentence length variance** — AI text tends toward uniform sentence lengths; human writing varies more.
2. **Type-token ratio (TTR)** — vocabulary diversity (unique words / total words). AI often sits in a narrow "safe" middle range.
3. **Punctuation density** — ratio of punctuation characters to total characters. AI tends toward regular, predictable punctuation patterns.

**Output format:** A float `stylometry_score` in `[0.0, 1.0]` where higher values mean more AI-like structural uniformity.

**Why it differs between human and AI:** Human writers have natural rhythm irregularities — short bursts, long tangents, inconsistent punctuation habits. AI output is statistically smoother.

**Blind spots:**
- Deliberately minimalist poetry or prose (short, repetitive sentences) scores as AI-like.
- Academic or legal writing with consistent formal structure scores as AI-like even when human-written.
- Texts with heavy lists or bullet formatting distort punctuation metrics.

**Weight in combined score:** 40%

---

### Combining Signals into a Confidence Score

```
base_score = (0.60 × llm_score) + (0.40 × stylometry_score)
```

**Disagreement dampening (false-positive protection):** When the LLM scores high-AI (≥ 0.60) but stylometry strongly disagrees (< 0.35), the combined score is pulled toward uncertain. This is asymmetric — moderate stylometry agreement does not dampen a confident LLM score, but strong structural evidence of human writing prevents a high-confidence AI label.

Final confidence is clamped to `[0.0, 1.0]` and rounded to two decimal places.

---

## Uncertainty Representation

**What does 0.6 mean?** A confidence of 0.60 means "moderately likely AI-generated, but not conclusive." The system is saying the evidence leans AI but does not meet the threshold for a definitive label. Users see the **Uncertain** transparency label, not a high-confidence AI label.

**Thresholds:**

| Confidence Range | Attribution | Label Variant |
|-----------------|-------------|---------------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.36 – 0.74 | `uncertain` | Uncertain |
| ≤ 0.35 | `likely_human` | High-confidence human |

**Calibration approach:** The wide uncertain band (0.36–0.74) intentionally avoids binary flip-at-0.5 behavior. A score of 0.51 and 0.95 produce meaningfully different user-facing labels. Disagreement dampening further prevents borderline cases from reaching high-confidence AI territory without both signals agreeing.

**Validation plan:** Test with four deliberately chosen inputs — clearly AI, clearly human, formal human (borderline), lightly edited AI (borderline) — and verify scores span the range and map to different labels.

---

## Transparency Label Design

### High-Confidence AI (confidence ≥ 0.75)

> **Likely AI-Generated** — Our analysis indicates this content was probably created with AI assistance. We are fairly confident in this assessment. If you wrote this yourself, you can submit an appeal for human review.

### High-Confidence Human (confidence ≤ 0.35)

> **Likely Human-Written** — Our analysis indicates this content was probably written by a person without significant AI assistance. We are fairly confident in this assessment.

### Uncertain (confidence 0.36 – 0.74)

> **Attribution Unclear** — We could not confidently determine how this content was created. This is not an accusation — many writing styles, including formal or edited prose, fall in this range. Creators may submit an appeal if they believe they were misclassified.

---

## Appeals Workflow

**Who can appeal:** Any creator who received a classification on their submitted content. The appeal request must include the `content_id` from the original `/submit` response.

**Required information:** `creator_reasoning` — a free-text explanation of why the creator believes the classification is wrong (e.g., personal context, writing process, non-native English formality).

**System actions on appeal:**
1. Validate `content_id` exists in storage.
2. Update content `status` from `classified` → `under_review`.
3. Append an audit log entry with `event_type: "appeal"`, the original classification, both signal scores, confidence, and the creator's reasoning.
4. Return confirmation with updated status.

**What a human reviewer would see:** Content ID, original text, original attribution + confidence, both individual signal scores, timestamp of classification, creator's appeal reasoning, and current status `under_review`. No automated re-classification — a human reviewer would decide.

---

## Anticipated Edge Cases

1. **Formal academic or policy writing by humans:** Stylometric heuristics penalize uniform sentence structure and moderate vocabulary diversity — the same patterns common in AI output. A human economist's blog post about monetary policy may score 0.55–0.70 (uncertain or borderline AI) even when entirely human-written. Mitigation: wide uncertain band + appeals path.

2. **Minimalist poetry with repetition:** Short, repetitive lines ("I am here / you are there / we are nowhere") produce low sentence-length variance and low TTR, scoring high on stylometry. Combined with an LLM that sees poetic structure as "crafted," this can produce false AI signals. Mitigation: disagreement dampening if LLM and stylometry diverge; appeals workflow.

3. **Very short submissions (< 30 words):** Both signals lack sufficient text for reliable analysis. The system should still process but scores will cluster near uncertain. Documented as a known limitation.

4. **Lightly edited AI output:** A human who heavily edits AI-generated draft may produce mid-range scores (0.45–0.65) — correctly landing in "uncertain" rather than falsely labeling as human.

---

## Architecture

Provenance Guard is a Flask API backed by SQLite. A submission enters through `POST /submit`, passes through two independent detection signals (LLM + stylometry), gets combined into a confidence score, maps to a transparency label, and is persisted with a structured audit log entry. Appeals enter through `POST /appeal`, update the content status to `under_review`, and append an appeal record to the audit log.

```
                    SUBMISSION FLOW
                    ===============

  Client                Flask API              Detection Pipeline           Storage
    |                       |                          |                        |
    |  POST /submit         |                          |                        |
    |  {text, creator_id}   |                          |                        |
    |---------------------->|                          |                        |
    |                       |  raw text                |                        |
    |                       |------------------------->|                        |
    |                       |                          |                        |
    |                       |                    +-------+--------+               |
    |                       |                    | Signal 1: LLM  |               |
    |                       |                    | (Groq API)     |               |
    |                       |                    | -> llm_score   |               |
    |                       |                    +-------+--------+               |
    |                       |                          |                        |
    |                       |                    +-------+--------+               |
    |                       |                    | Signal 2:      |               |
    |                       |                    | Stylometry     |               |
    |                       |                    | -> stylo_score |               |
    |                       |                    +-------+--------+               |
    |                       |                          |                        |
    |                       |                    +-------+--------+               |
    |                       |                    | Confidence     |               |
    |                       |                    | Scoring        |               |
    |                       |                    | -> confidence  |               |
    |                       |                    +-------+--------+               |
    |                       |                          |                        |
    |                       |                    +-------+--------+               |
    |                       |                    | Label          |               |
    |                       |                    | Generator      |               |
    |                       |                    | -> label text  |               |
    |                       |                    +-------+--------+               |
    |                       |                          |                        |
    |                       |  classification result   |                        |
    |                       |<-------------------------|                        |
    |                       |                          |                        |
    |                       |  write audit entry       |                        |
    |                       |--------------------------------------------------->|
    |                       |                          |                        |
    |  JSON response        |                          |                        |
    |  {content_id,         |                          |                        |
    |   attribution,        |                          |                        |
    |   confidence, label}  |                          |                        |
    |<----------------------|                          |                        |


                     APPEAL FLOW
                     ===========

  Client                Flask API              Storage (SQLite)
    |                       |                        |
    |  POST /appeal         |                        |
    |  {content_id,         |                        |
    |   creator_reasoning}  |                        |
    |---------------------->|                        |
    |                       |  lookup content        |
    |                       |----------------------->|
    |                       |  original decision     |
    |                       |<-----------------------|
    |                       |                        |
    |                       |  update status         |
    |                       |  -> under_review       |
    |                       |----------------------->|
    |                       |                        |
    |                       |  append appeal log     |
    |                       |----------------------->|
    |                       |                        |
    |  confirmation         |                        |
    |<----------------------|                        |
```

**Narrative:** When a creator submits text, the API generates a unique `content_id`, runs both detection signals in sequence, combines their scores with disagreement dampening, maps the result to one of three transparency labels, writes a structured audit log entry, and returns the full classification to the client. If the creator disagrees, they POST an appeal with their reasoning; the system updates the content status to `under_review` and logs the appeal alongside the original decision for human review.

---

## AI Tool Plan

### M3 — Submission Endpoint + First Signal

**Spec sections provided:** Detection Signals (Signal 1) + Architecture diagram.

**Request:** Generate Flask app skeleton with `POST /submit` route stub, SQLite audit log helper, `GET /log` endpoint, and the Groq LLM signal function returning a 0–1 score.

**Verification:** Run Flask locally; POST a test submission; confirm JSON response includes `content_id`, `attribution`, `confidence`, `label`; confirm `GET /log` returns a structured entry with `llm_score`.

### M4 — Second Signal + Confidence Scoring

**Spec sections provided:** Detection Signals (Signal 2) + Uncertainty Representation + Architecture diagram.

**Request:** Generate stylometry signal function (sentence variance, TTR, punctuation density) and confidence scoring logic with disagreement dampening per spec thresholds.

**Verification:** Test four sample texts (clearly AI, clearly human, formal human, edited AI); print both signal scores and combined confidence; confirm scores vary meaningfully and map to different label categories.

### M5 — Production Layer

**Spec sections provided:** Transparency Label Design + Appeals Workflow + Architecture diagram.

**Request:** Generate label mapping function (three variants per exact text in spec) and `POST /appeal` endpoint with status update and audit logging. Add Flask-Limiter to `/submit` (10/minute, 100/day).

**Verification:** Submit texts producing each label variant; file an appeal and confirm `status: under_review` in log; send 12 rapid requests and confirm 429 responses after the 10th.

---

## API Surface

| Endpoint | Method | Body | Response |
|----------|--------|------|----------|
| `/submit` | POST | `{ "text": string, "creator_id": string }` | `{ content_id, attribution, confidence, label, llm_score, stylometry_score, status }` |
| `/appeal` | POST | `{ "content_id": string, "creator_reasoning": string }` | `{ content_id, status, message }` |
| `/log` | GET | — | `{ entries: [...] }` |
| `/health` | GET | — | `{ status: "ok" }` |
