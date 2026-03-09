from datetime import datetime
from app import db


# -----------------------------------------------------
# RESUME TABLE
# -----------------------------------------------------

class Resume(db.Model):

    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)

    file_name = db.Column(db.String(255), nullable=False)

    file_hash = db.Column(db.String(64), unique=True, index=True)   # REQUIRED for deduplication

    job_role = db.Column(db.String(120), nullable=False)

    job_description = db.Column(db.Text)

    raw_text = db.Column(db.Text)

    submitted_by = db.Column(db.String(120))

    status = db.Column(db.String(50), default="processing")

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    bias_scores = db.relationship("BiasScore", backref="resume", lazy=True)
    anonymized = db.relationship("AnonymizedResume", backref="resume", lazy=True)
    audit_logs = db.relationship("AuditLog", backref="resume", lazy=True)

    def to_dict(self):

        return {
            "id": self.id,
            "file_name": self.file_name,
            "job_role": self.job_role,
            "submitted_by": self.submitted_by,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
        }


# -----------------------------------------------------
# BIAS SCORE TABLE
# -----------------------------------------------------

class BiasScore(db.Model):

    __tablename__ = "bias_scores"

    id = db.Column(db.Integer, primary_key=True)

    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id"), nullable=False)

    overall_score = db.Column(db.Float, nullable=False, default=0.0)

    skill_relevance_score = db.Column(db.Float, default=0.0)

    experience_score = db.Column(db.Float, default=0.0)

    education_score = db.Column(db.Float, default=0.0)

    keyword_match_score = db.Column(db.Float, default=0.0)

    feature_importances = db.Column(db.JSON)

    model_version = db.Column(db.String(50))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):

        return {
            "overall_score": self.overall_score,
            "skill_relevance_score": self.skill_relevance_score,
            "experience_score": self.experience_score,
            "education_score": self.education_score,
            "keyword_match_score": self.keyword_match_score,
            "model_version": self.model_version,
        }


# -----------------------------------------------------
# ANONYMIZED RESUME TABLE
# -----------------------------------------------------

class AnonymizedResume(db.Model):

    __tablename__ = "anonymized_resumes"

    id = db.Column(db.Integer, primary_key=True)

    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id"), nullable=False)

    anonymized_text = db.Column(db.Text)

    pii_detected = db.Column(db.JSON)

    rules_applied = db.Column(db.JSON)

    token_count_original = db.Column(db.Integer)

    token_count_anonymized = db.Column(db.Integer)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):

        return {
            "resume_id": self.resume_id,
            "anonymized_text": self.anonymized_text,
            "pii_detected": self.pii_detected,
            "rules_applied": self.rules_applied,
        }


# -----------------------------------------------------
# FAIRNESS REPORT
# -----------------------------------------------------

class FairnessReport(db.Model):

    __tablename__ = "fairness_reports"

    id = db.Column(db.Integer, primary_key=True)

    job_role = db.Column(db.String(100), nullable=False)

    report_data = db.Column(db.JSON)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# -----------------------------------------------------
# AUDIT LOG
# -----------------------------------------------------

class AuditLog(db.Model):

    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)

    resume_id = db.Column(db.Integer, db.ForeignKey("resumes.id"))

    action = db.Column(db.String(100))

    actor = db.Column(db.String(100))

    ip_address = db.Column(db.String(50))

    user_agent = db.Column(db.String(255))

    details = db.Column(db.JSON)

    created_at = db.Column(db.DateTime, server_default=db.func.now())

    def to_dict(self):

        return {
            "id": self.id,
            "resume_id": self.resume_id,
            "action": self.action,
            "actor": self.actor,
            "created_at": str(self.created_at)
        }


# -----------------------------------------------------
# USER TABLE
# -----------------------------------------------------

class User(db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(db.String(200), unique=True, nullable=False)

    password_hash = db.Column(db.String(255), nullable=False)

    full_name = db.Column(db.String(200), nullable=False)

    role = db.Column(db.String(50), default="reviewer")

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # 👇 ADD THIS CONSTRUCTOR
    def __init__(self, email, password_hash, full_name, role="reviewer"):
        self.email = email
        self.password_hash = password_hash
        self.full_name = full_name
        self.role = role

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "created_at": self.created_at
        }