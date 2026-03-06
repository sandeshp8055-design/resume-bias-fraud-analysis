import logging
import json

from flask import Blueprint, request, jsonify
from sqlalchemy.exc import SQLAlchemyError

from app import limiter, db
from app.services.resume_service import (
    ResumeService,
    ResumeServiceError,
    DuplicateResumeError
)

from app.utils.validators import validate_submit_payload
from app.utils.file_parsers import extract_text_from_bytes

logger = logging.getLogger(__name__)

# --------------------------------
# Blueprint
# --------------------------------

resume_bp = Blueprint(
    "resumes",
    __name__,
    url_prefix="/api/v1/resumes"
)

_service = ResumeService()


# --------------------------------
# Audit Context
# --------------------------------

def _audit_context():
    return {
        "ip_address": request.remote_addr or "",
        "user_agent": request.headers.get("User-Agent", "")[:255],
    }


# --------------------------------
# SUBMIT RESUME
# --------------------------------

@resume_bp.route("/submit", methods=["POST"])
@limiter.limit("30 per hour")
def submit_resume():

    try:

        payload = request.get_json(silent=True)

        # ------------------------------
        # Handle form-data uploads
        # ------------------------------

        if not payload:
            payload = {}

            payload["text"] = request.form.get("text")
            payload["file_name"] = request.form.get("file_name")
            payload["job_role"] = request.form.get("job_role")
            payload["job_description"] = request.form.get("job_description")
            payload["submitted_by"] = request.form.get("submitted_by")

            if request.files:

                file_field = request.files.get("file")

                if file_field:

                    raw_bytes = file_field.read()

                    extracted = extract_text_from_bytes(
                        file_field.filename or "",
                        raw_bytes
                    )

                    if not payload.get("text"):
                        payload["text"] = extracted

                    if not payload.get("file_name"):
                        payload["file_name"] = file_field.filename

        if not payload or not payload.get("text"):
            return jsonify({
                "error": "Request must contain resume text or file"
            }), 400

        # ------------------------------
        # Validation
        # ------------------------------

        errors = validate_submit_payload(payload)

        if errors:
            return jsonify({
                "error": "Validation failed",
                "details": errors
            }), 422

        ctx = _audit_context()

        # ------------------------------
        # Process Resume
        # ------------------------------

        result = _service.submit_resume(
            raw_text=payload["text"],
            file=request.files.get("file"),
            file_name=payload.get("file_name", ""),
            job_role=payload.get("job_role", ""),
            submitted_by=payload.get("submitted_by", request.remote_addr),
            job_description=payload.get("job_description", ""),
            ip_address=ctx["ip_address"],
            user_agent=ctx["user_agent"],
        )

        return jsonify(result), 201

    except DuplicateResumeError as e:

        return jsonify({
            "error": "Duplicate resume",
            "message": str(e)
        }), 409

    except ResumeServiceError as e:

        return jsonify({
            "error": str(e)
        }), 400

    except Exception as e:

        logger.exception("Unexpected error in submit_resume")

        return jsonify({
            "error": "Internal server error",
            "debug": str(e)
        }), 500


# --------------------------------
# LIST RESUMES
# --------------------------------

@resume_bp.route("/", methods=["GET"])
@limiter.limit("100 per hour")
def list_resumes():

    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)

    status = request.args.get("status")
    job_role = request.args.get("job_role")

    try:

        result = _service.list_resumes( # type: ignore
            page=page,
            per_page=per_page,
            status=status,
            job_role=job_role
        )

        return jsonify(result), 200

    except Exception as e:

        logger.exception("Error listing resumes")

        return jsonify({
            "error": "Failed to fetch resumes",
            "debug": str(e)
        }), 500


# --------------------------------
# GET SINGLE RESUME
# --------------------------------

@resume_bp.route("/<int:resume_id>", methods=["GET"])
def get_resume(resume_id):

    from app.models.models import Resume

    resume = Resume.query.get_or_404(resume_id)

    return jsonify(resume.to_dict()), 200


# --------------------------------
# GET SCORE
# --------------------------------

@resume_bp.route("/<int:resume_id>/score", methods=["GET"])
def get_score(resume_id):

    try:

        data = _service.get_score(resume_id) # type: ignore

        if data is None:
            return jsonify({"error": "Score not found"}), 404

        return jsonify(data), 200

    except Exception as e:

        logger.exception("Score fetch error")

        return jsonify({
            "error": "Failed to fetch score",
            "debug": str(e)
        }), 500


# --------------------------------
# GET AUDIT TRAIL
# --------------------------------

@resume_bp.route("/<int:resume_id>/audit", methods=["GET"])
def get_audit_trail(resume_id):

    try:

        logs = _service.get_audit_trail(resume_id) # type: ignore

        return jsonify({
            "resume_id": resume_id,
            "audit_trail": logs
        }), 200

    except Exception as e:

        logger.exception("Audit trail fetch error")

        return jsonify({
            "error": "Failed to fetch audit trail",
            "debug": str(e)
        }), 500


# --------------------------------
# DELETE RESUME
# --------------------------------

@resume_bp.route("/<int:resume_id>", methods=["DELETE"])
@limiter.limit("10 per hour")
def delete_resume(resume_id):

    from app.models.models import Resume, AuditLog

    try:

        resume = Resume.query.get_or_404(resume_id)

        deletion_log = AuditLog(
            resume_id=None, # type: ignore
            action="RESUME_DELETED", # type: ignore
            actor=request.args.get("requested_by", request.remote_addr), # type: ignore
            ip_address=request.remote_addr, # type: ignore
            details=json.dumps({ # type: ignore
                "deleted_resume_id": resume_id,
                "file_name": resume.file_name,
                "job_role": resume.job_role
            }),
        )

        db.session.add(deletion_log)
        db.session.delete(resume)
        db.session.commit()

        return jsonify({
            "message": "Resume deleted successfully",
            "resume_id": resume_id
        }), 200

    except SQLAlchemyError as e:

        db.session.rollback()

        logger.exception("Database error during delete")

        return jsonify({
            "error": "Database error",
            "debug": str(e)
        }), 500

    except Exception as e:

        logger.exception("Unexpected delete error")

        return jsonify({
            "error": "Internal server error",
            "debug": str(e)
        }), 500