# app/routes/analytics.py

import logging
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models.models import Resume, BiasScore
from app.utils.bias_scorer import FairnessAnalyzer

logger = logging.getLogger(__name__)

# Blueprint with correct URL prefix
analytics_bp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/api/v1/analytics"
)


@analytics_bp.route("/fairness", methods=["GET"])
@jwt_required()
def fairness_analysis():
    """
    GET /api/v1/analytics/fairness?job_role=Data Scientist

    Requires Bearer Token.
    Returns fairness report for processed resumes.
    """

    try:
        job_role = request.args.get("job_role", "").strip()

        if not job_role:
            return jsonify({
                "error": "job_role parameter is required"
            }), 400

        # Debug log
        logger.info(f"Fairness requested for job_role: {job_role}")

        # Query processed resumes
        scores_query = (
            db.session.query(BiasScore.overall_score)
            .join(Resume, Resume.id == BiasScore.resume_id)
            .filter(Resume.job_role.ilike(f"%{job_role}%"))
            .filter(Resume.status == "processed")
            .all()
        )

        scores = [row[0] for row in scores_query]

        if not scores:
            return jsonify({
                "error": "No processed resumes found for this job role"
            }), 404

        # Compute fairness report
        report = FairnessAnalyzer.compute_fairness_report(
            scores=scores,
            job_role=job_role
        )

        return jsonify({
            "status": "success",
            "job_role": job_role,
            "total_resumes": len(scores),
            "fairness_report": report
        }), 200

    except SQLAlchemyError as db_error:
        logger.exception("Database error occurred")
        return jsonify({
            "error": "Database error",
            "details": str(db_error)
        }), 500

    except Exception as e:
        logger.exception("Unexpected error occurred")
        return jsonify({
            "error": "Internal server error",
            "details": str(e)
        }), 500