import hashlib
import logging
from typing import Dict, Optional

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app import db
from app.models.models import Resume, AnonymizedResume, BiasScore, AuditLog
from app.utils.anonymizer import ResumeAnonymizer
from app.utils.bias_scorer import BiasNeutralScorer

logger = logging.getLogger(__name__)


class ResumeServiceError(Exception):
    pass


class DuplicateResumeError(ResumeServiceError):
    pass


class ResumeService:

    def __init__(self, anonymizer=None, scorer=None):
        self._anonymizer = anonymizer
        self._scorer = scorer


    # --------------------------------------------------
    # MAIN PIPELINE
    # --------------------------------------------------

    def submit_resume(
        self,
        raw_text: str,
        file_name: str = "",
        job_role: str = "",
        submitted_by: str = "system",
        ip_address: str = "",
        user_agent: str = "",
        job_description: str = "",
    ) -> Dict:

        self._validate_resume_text(raw_text)

        # ---------------------------
        # HASH FOR DEDUPLICATION
        # ---------------------------

        file_hash = self._compute_hash(raw_text)

        existing = Resume.query.filter_by(file_hash=file_hash).first()

        if existing:
            raise DuplicateResumeError(
                f"Duplicate resume detected (id={existing.id})"
            )

        try:

            # ---------------------------
            # SAVE RAW RESUME
            # ---------------------------

            resume = Resume(
                raw_text=raw_text,
                file_name=file_name,
                file_hash=file_hash,
                job_role=job_role,
                submitted_by=submitted_by,
                status="processing",
            )

            db.session.add(resume)
            db.session.flush()

            # ---------------------------
            # AUDIT LOG
            # ---------------------------

            self._write_audit(
                resume_id=resume.id,
                action="RESUME_SUBMITTED",
                actor=submitted_by,
                ip_address=ip_address,
                user_agent=user_agent,
                details={"file_name": file_name, "job_role": job_role},
            )

            # ---------------------------
            # ANONYMIZE
            # ---------------------------

            anon_result = self._get_anonymizer().anonymize(raw_text)

            anon_record = AnonymizedResume(
                resume_id=resume.id,
                anonymized_text=anon_result.anonymized_text,
                pii_detected=anon_result.pii_detected,
                rules_applied=anon_result.rules_applied,
                token_count_original=anon_result.original_length,
                token_count_anonymized=anon_result.anonymized_length,
            )

            db.session.add(anon_record)

            # ---------------------------
            # SCORE
            # ---------------------------

            score_result = self._get_scorer().score(
                anon_result.anonymized_text,
                job_description=job_description,
            )

            bias_score = BiasScore(
                resume_id=resume.id,
                overall_score=score_result.overall_score,
                skill_relevance_score=score_result.skill_relevance_score,
                experience_score=score_result.experience_score,
                education_score=score_result.education_score,
                keyword_match_score=score_result.keyword_match_score,
                feature_importances=score_result.feature_importances,
                model_version=score_result.model_version,
            )

            db.session.add(bias_score)

            resume.status = "processed"

            db.session.commit()

            return {
                "resume_id": resume.id,
                "anonymized_resume_id": anon_record.id,
                "status": "processed",
                "score": bias_score.to_dict(),
            }

        except IntegrityError as e:

            db.session.rollback()
            raise DuplicateResumeError("Duplicate resume submission") from e

        except Exception as e:

            db.session.rollback()

            if "resume" in locals():
                self._mark_failed(resume.id)

            logger.exception("Pipeline error")

            raise ResumeServiceError(str(e)) from e


    # --------------------------------------------------
    # HELPERS
    # --------------------------------------------------

    def _get_anonymizer(self):

        if self._anonymizer is None:

            cfg = current_app.config

            self._anonymizer = ResumeAnonymizer({
                "anonymize_name": cfg.get("ANONYMIZE_NAME", True),
                "anonymize_email": cfg.get("ANONYMIZE_EMAIL", True),
                "anonymize_phone": cfg.get("ANONYMIZE_PHONE", True),
            })

        return self._anonymizer


    def _get_scorer(self):

        if self._scorer is None:
            self._scorer = BiasNeutralScorer()

        return self._scorer


    @staticmethod
    def _compute_hash(text: str):

        return hashlib.sha256(text.encode("utf-8")).hexdigest()


    @staticmethod
    def _validate_resume_text(text: str):

        if not text:
            raise ResumeServiceError("Resume text cannot be empty")

        if len(text) < 50:
            raise ResumeServiceError("Resume text must be at least 50 characters")


    @staticmethod
    def _write_audit(resume_id, action, actor="system",
                     ip_address="", user_agent="", details=None):

        log = AuditLog(
            resume_id=resume_id,
            action=action,
            actor=actor,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details or {}
        )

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