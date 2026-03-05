"""
Screening Routes
================
POST /api/v1/screening/batch   → Batch process resumes
GET  /api/v1/screening/compare → Compare candidate scores
"""

import logging
from flask import Blueprint, request, jsonify

logger = logging.getLogger(__name__)

# Create Blueprint
screening_bp = Blueprint("screening", __name__)


# ---------------------------------------------------
# Batch Resume Screening
# ---------------------------------------------------
@screening_bp.route("/batch", methods=["POST"])
def batch_process():
    """
    Submit multiple resumes for screening.

    Body JSON:
    {
      "resumes": [
        {
          "text": "...",
          "file_name": "...",
          "job_role": "...",
          "job_description": "..."
        }
      ]
    }
    """

    payload = request.get_json(silent=True)

    if not payload or "resumes" not in payload:
        return jsonify({"error": "Missing 'resumes' array"}), 400

    resumes = payload["resumes"]

    if not isinstance(resumes, list) or len(resumes) == 0:
        return jsonify({"error": "resumes must be a non-empty list"}), 400

    if len(resumes) > 20:
        return jsonify({"error": "Maximum 20 resumes allowed per batch"}), 400

    results = []

    for idx, resume in enumerate(resumes):

        text = resume.get("text")
        file_name = resume.get("file_name", f"resume_{idx}")
        job_role = resume.get("job_role", "")
        job_description = resume.get("job_description", "")

        if not text:
            results.append({
                "index": idx,
                "status": "failed",
                "error": "Missing resume text"
            })
            continue

        # Dummy scoring logic (replace later with ML model)
        score = min(100, len(text) % 100)

        results.append({
            "index": idx,
            "status": "success",
            "file_name": file_name,
            "job_role": job_role,
            "score": score,
            "decision": "Shortlisted" if score > 60 else "Rejected"
        })

    success_count = sum(1 for r in results if r["status"] == "success")

    return jsonify({
        "processed": len(results),
        "succeeded": success_count,
        "failed": len(results) - success_count,
        "results": results
    }), 200


# ---------------------------------------------------
# Compare Candidates by Job Role
# ---------------------------------------------------
@screening_bp.route("/compare", methods=["GET"])
def compare_scores():
    """
    Compare candidate scores by job role.

    Query:
    /api/v1/screening/compare?job_role=Data Scientist
    """

    job_role = request.args.get("job_role", "").strip()

    if not job_role:
        return jsonify({"error": "job_role query parameter required"}), 400

    # Dummy ranking results
    ranked = [
        {
            "rank": 1,
            "file_name": "john_resume.pdf",
            "score": 92
        },
        {
            "rank": 2,
            "file_name": "alice_resume.pdf",
            "score": 87
        },
        {
            "rank": 3,
            "file_name": "mike_resume.pdf",
            "score": 80
        }
    ]

    return jsonify({
        "job_role": job_role,
        "total": len(ranked),
        "ranked_candidates": ranked
    }), 200