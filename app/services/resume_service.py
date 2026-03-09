import hashlib
import logging
import time
from typing import Dict, Any

from sqlalchemy.exc import IntegrityError

from app import db
from app.models.models import Resume, AnonymizedResume, BiasScore, AuditLog
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class ResumeServiceError(Exception):
    pass


class DuplicateResumeError(ResumeServiceError):
    pass


class ResumeService:

    def __init__(self):
        self.llm = LLMService()

    # --------------------------------------------------
    # MAIN PIPELINE
    # --------------------------------------------------

    def submit_resume(
        self,
        raw_text: str,
        file=None,
        file_name: str = "",
        job_role: str = "",
        submitted_by: str = "system",
        ip_address: str = "",
        user_agent: str = "",
        job_description: str = "",
    ) -> Dict[str, Any]:

        self._validate_resume_text(raw_text)

        start_time = time.time()

        file_content = file.read() if file else raw_text.encode()

        if file:
            file.seek(0)

        file_hash = self._compute_hash(file_content)

        existing = Resume.query.filter_by(file_hash=file_hash).first()

        if existing:
            logger.warning(f"Duplicate resume detected: {existing.id}")

            return {
                "resume_id": existing.id,
                "status": "duplicate",
                "message": "Resume already exists",
            }

        resume = None

        try:

            # -----------------------------
            # SAVE RAW RESUME
            # -----------------------------

            resume = Resume()
            resume.raw_text = raw_text
            resume.file_name = file_name
            resume.file_hash = file_hash
            resume.job_role = job_role
            resume.submitted_by = submitted_by
            resume.status = "processing"

            db.session.add(resume)
            db.session.flush()

            # -----------------------------
            # AUDIT LOG
            # -----------------------------

            self._write_audit(
                resume_id=resume.id,
                action="RESUME_SUBMITTED",
                actor=submitted_by,
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "file_name": file_name,
                    "job_role": job_role,
                },
            )

            # -----------------------------
            # LLM ANALYSIS
            # -----------------------------

            analysis = self.llm.analyze_resume(raw_text, job_description)

            if not analysis:
                raise ResumeServiceError("LLM analysis failed")

            # -----------------------------
            # SAVE ANONYMIZED RESUME
            # -----------------------------

            anonymized_record = AnonymizedResume()
            anonymized_record.resume_id = resume.id
            anonymized_record.anonymized_text = analysis.get("anonymized_text", raw_text)
            anonymized_record.pii_detected = analysis.get("pii_detected", {}) or {}
            anonymized_record.rules_applied = {}
            anonymized_record.token_count_original = None
            anonymized_record.token_count_anonymized = None

            db.session.add(anonymized_record)

            # -----------------------------
            # SAVE BIAS SCORE
            # -----------------------------

            bias_score = BiasScore()
            bias_score.resume_id = resume.id
            bias_score.overall_score = float(analysis.get("overall_score", 0))
            bias_score.skill_relevance_score = analysis.get("skill_relevance_score", 0)
            bias_score.experience_score = analysis.get("experience_score", 0)
            bias_score.education_score = analysis.get("education_score", 0)
            bias_score.keyword_match_score = analysis.get("keyword_match_score", 0)
            bias_score.feature_importances = {}
            bias_score.model_version = "llm-v1"

            db.session.add(bias_score)

            resume.status = "processed"

            db.session.commit()

            pipeline_time = round(time.time() - start_time, 3)

            logger.info(
                "Resume processed successfully",
                extra={
                    "resume_id": resume.id,
                    "job_role": job_role,
                    "processing_time": pipeline_time,
                },
            )

            return {
                "resume_id": resume.id,
                "anonymized_resume_id": anonymized_record.id,
                "status": "processed",
                "score": bias_score.to_dict(),
            }

        except IntegrityError as e:

            db.session.rollback()
            raise DuplicateResumeError("Duplicate resume submission") from e

        except Exception as e:

            db.session.rollback()

            if resume:
                self._mark_failed(resume.id)

            logger.exception("Resume processing pipeline failed")

            raise ResumeServiceError(str(e)) from e

    # --------------------------------------------------
    # LIST RESUMES
    # --------------------------------------------------

    def list_resumes(self, page=1, per_page=20, status=None, job_role=None):

        query = Resume.query

        if status:
            query = query.filter(Resume.status == status)

        if job_role:
            query = query.filter(Resume.job_role == job_role)

        pagination = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )

        resumes = [r.to_dict() for r in pagination.items]

        return {
            "page": page,
            "per_page": per_page,
            "total": pagination.total,
            "resumes": resumes
        }

    # --------------------------------------------------
    # HELPERS
    # --------------------------------------------------

    @staticmethod
    def _compute_hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def _validate_resume_text(text: str):

        if not text:
            raise ResumeServiceError("Resume text cannot be empty")

        if len(text) < 50:
            raise ResumeServiceError("Resume text must be at least 50 characters")

    @staticmethod
    def _write_audit(resume_id, action, actor="system",
                     ip_address="", user_agent="", details=None):

        log = AuditLog()
        log.resume_id = resume_id
        log.action = action
        log.actor = actor
        log.ip_address = ip_address
        log.user_agent = user_agent
        log.details = details or {}

        db.session.add(log)

    @staticmethod
    def _mark_failed(resume_id):

        try:

            r = db.session.get(Resume, resume_id)

            if r:
                r.status = "failed"

            db.session.commit()

        except Exception:

            db.session.rollback()