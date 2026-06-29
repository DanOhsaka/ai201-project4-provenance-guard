"""Flask application for Provenance Guard."""

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from app.labels import generate_label
from app.scoring import attribution_from_confidence, combine_scores
from app.signals.llm_signal import analyze_llm
from app.signals.stylometry_signal import analyze_stylometry
from app.storage import (
    append_audit_log,
    get_audit_log,
    get_content,
    init_db,
    save_submission,
    update_status,
)

load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

init_db()


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/api", methods=["GET"])
def api_info():
    return jsonify(
        {
            "service": "Provenance Guard",
            "message": "API is running. Use the endpoints below (POST routes need a tool like curl or Postman).",
            "endpoints": {
                "GET /": "Web dashboard",
                "GET /api": "This page",
                "GET /health": "Health check",
                "POST /submit": '{"text": "...", "creator_id": "..."}',
                "POST /appeal": '{"content_id": "...", "creator_reasoning": "..."}',
                "GET /log": "View audit log entries",
            },
        }
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    body = request.get_json(silent=True) or {}
    text = (body.get("text") or "").strip()
    creator_id = (body.get("creator_id") or "").strip()

    if not text:
        return jsonify({"error": "text is required"}), 400
    if not creator_id:
        return jsonify({"error": "creator_id is required"}), 400

    llm_result = analyze_llm(text)
    stylo_result = analyze_stylometry(text)

    llm_score = llm_result["ai_likelihood"]
    stylometry_score = stylo_result["score"]
    confidence = combine_scores(llm_score, stylometry_score)
    attribution = attribution_from_confidence(confidence)
    label = generate_label(confidence)

    content_id = save_submission(
        creator_id=creator_id,
        text=text,
        attribution=attribution,
        confidence=confidence,
        llm_score=llm_score,
        stylometry_score=stylometry_score,
        label=label,
    )

    return jsonify(
        {
            "content_id": content_id,
            "attribution": attribution,
            "confidence": confidence,
            "label": label,
            "llm_score": llm_score,
            "stylometry_score": stylometry_score,
            "status": "classified",
        }
    )


@app.route("/appeal", methods=["POST"])
def appeal():
    body = request.get_json(silent=True) or {}
    content_id = (body.get("content_id") or "").strip()
    creator_reasoning = (body.get("creator_reasoning") or "").strip()

    if not content_id:
        return jsonify({"error": "content_id is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning is required"}), 400

    content = get_content(content_id)
    if not content:
        return jsonify({"error": "content_id not found"}), 404

    update_status(content_id, "under_review")

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    appeal_entry = {
        "content_id": content_id,
        "creator_id": content["creator_id"],
        "timestamp": now,
        "event_type": "appeal",
        "original_attribution": content["attribution"],
        "original_confidence": content["confidence"],
        "llm_score": content["llm_score"],
        "stylometry_score": content["stylometry_score"],
        "appeal_reasoning": creator_reasoning,
        "status": "under_review",
    }
    append_audit_log(content_id, content["creator_id"], "appeal", appeal_entry)

    return jsonify(
        {
            "content_id": content_id,
            "status": "under_review",
            "message": "Appeal received. Your content is now under review.",
        }
    )


@app.route("/log", methods=["GET"])
def log():
    limit = request.args.get("limit", 50, type=int)
    return jsonify({"entries": get_audit_log(limit=limit)})


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(debug=True, port=port)
