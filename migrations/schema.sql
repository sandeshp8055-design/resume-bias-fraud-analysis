-- ============================================================
-- Bias Reduction Module — MySQL Schema
-- Run once to bootstrap the database
-- ============================================================

CREATE DATABASE IF NOT EXISTS bias_reduction CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE bias_reduction;

-- ── Resumes ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS resumes (
    id           VARCHAR(36) PRIMARY KEY,
    raw_text     LONGTEXT    NOT NULL,
    file_name    VARCHAR(255),
    file_hash    VARCHAR(64)  UNIQUE,        -- SHA-256 for deduplication
    submitted_by VARCHAR(100),
    job_role     VARCHAR(255),
    status       ENUM('pending','processed','failed') DEFAULT 'pending' NOT NULL,
    created_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX ix_resumes_status (status),
    INDEX ix_resumes_job_role (job_role),
    INDEX ix_resumes_created (created_at)
) ENGINE=InnoDB;

-- ── Anonymized Resumes ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS anonymized_resumes (
    id                      VARCHAR(36) PRIMARY KEY,
    resume_id               VARCHAR(36) NOT NULL UNIQUE,
    anonymized_text         LONGTEXT    NOT NULL,
    pii_detected            JSON,
    rules_applied           JSON,
    token_count_original    INT,
    token_count_anonymized  INT,
    created_at              DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_anon_resume FOREIGN KEY (resume_id)
        REFERENCES resumes(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ── Bias Scores ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bias_scores (
    id                    VARCHAR(36) PRIMARY KEY,
    resume_id             VARCHAR(36) NOT NULL UNIQUE,
    overall_score         FLOAT       NOT NULL,
    skill_relevance_score FLOAT,
    experience_score      FLOAT,
    education_score       FLOAT,
    keyword_match_score   FLOAT,
    feature_importances   JSON,
    model_version         VARCHAR(50) NOT NULL,
    scored_at             DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_score_resume FOREIGN KEY (resume_id)
        REFERENCES resumes(id) ON DELETE CASCADE,
    INDEX ix_score_overall (overall_score DESC)
) ENGINE=InnoDB;

-- ── Audit Logs (Immutable) ────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_logs (
    id          VARCHAR(36)  PRIMARY KEY,
    resume_id   VARCHAR(36),              -- nullable (e.g., deletion logs)
    action      VARCHAR(100) NOT NULL,
    actor       VARCHAR(100),
    ip_address  VARCHAR(45),
    user_agent  VARCHAR(255),
    details     JSON,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_resume FOREIGN KEY (resume_id)
        REFERENCES resumes(id) ON DELETE CASCADE,
    INDEX ix_audit_resume_action (resume_id, action),
    INDEX ix_audit_created (created_at)
) ENGINE=InnoDB;

-- ── Fairness Reports ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS fairness_reports (
    id                        VARCHAR(36) PRIMARY KEY,
    job_role                  VARCHAR(255) NOT NULL,
    total_resumes_analyzed    INT  DEFAULT 0,
    avg_score                 FLOAT,
    score_std_dev             FLOAT,
    score_distribution        JSON,
    disparate_impact_ratio    FLOAT,
    passes_fairness_threshold TINYINT(1),
    recommendations           JSON,
    generated_at              DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_fr_job_role (job_role),
    INDEX ix_fr_generated (generated_at)
) ENGINE=InnoDB;

-- ── App User (least-privilege) ────────────────────────────────
CREATE USER IF NOT EXISTS 'app_user'@'%' IDENTIFIED BY 'change_me_in_prod';
GRANT SELECT, INSERT, UPDATE, DELETE ON bias_reduction_db.* TO 'app_user'@'%';
FLUSH PRIVILEGES;
