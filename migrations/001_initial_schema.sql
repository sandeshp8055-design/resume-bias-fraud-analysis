-- migrations/001_initial_schema.sql
-- Bias Reduction Module - Initial DB Schema
-- Run with: mysql -u root -p bias_reduction_db < migrations/001_initial_schema.sql

CREATE DATABASE IF NOT EXISTS bias_reduction
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE bias_reduction;

-- ── Users ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            VARCHAR(36)  PRIMARY KEY,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name     VARCHAR(255) NOT NULL,
    role          ENUM('admin', 'recruiter', 'reviewer') NOT NULL DEFAULT 'reviewer',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_email (email),
    INDEX idx_users_role  (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Job Postings ───────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS job_postings (
    id                 VARCHAR(36)  PRIMARY KEY,
    title              VARCHAR(255) NOT NULL,
    department         VARCHAR(100),
    description        TEXT,
    required_skills    JSON,
    minimum_experience INT          NOT NULL DEFAULT 0,
    is_active          BOOLEAN      NOT NULL DEFAULT TRUE,
    created_by         VARCHAR(36)  NOT NULL,
    created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE RESTRICT,
    INDEX idx_job_postings_active (is_active),
    INDEX idx_job_postings_created_by (created_by)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Resumes ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS resumes (
    id                    VARCHAR(36) PRIMARY KEY,
    job_posting_id        VARCHAR(36) NOT NULL,
    uploaded_by           VARCHAR(36) NOT NULL,
    original_filename     VARCHAR(500),
    original_content      MEDIUMTEXT,                                -- PII — restrict access
    original_metadata     JSON,                                      -- PII — detected names, etc.
    anonymized_content    MEDIUMTEXT,                                -- Safe for reviewers
    anonymized_metadata   JSON,                                      -- Skills, experience, education
    bias_score            FLOAT,
    bias_flags            JSON,
    anonymization_report  JSON,
    status                ENUM('pending','anonymized','reviewed','shortlisted','rejected')
                            NOT NULL DEFAULT 'pending',
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    anonymized_at         DATETIME,
    updated_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (job_posting_id) REFERENCES job_postings(id) ON DELETE RESTRICT,
    FOREIGN KEY (uploaded_by)    REFERENCES users(id)        ON DELETE RESTRICT,
    INDEX idx_resumes_job_posting (job_posting_id),
    INDEX idx_resumes_status      (status),
    INDEX idx_resumes_bias_score  (bias_score),
    INDEX idx_resumes_created_at  (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Screening Results ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS screening_results (
    id                        VARCHAR(36) PRIMARY KEY,
    resume_id                 VARCHAR(36) NOT NULL UNIQUE,
    reviewed_by               VARCHAR(36),
    skill_match_score         FLOAT,
    experience_score          FLOAT,
    overall_score             FLOAT,
    recommendation            ENUM('strong_yes','yes','maybe','no','strong_no'),
    reviewer_notes            TEXT,
    demographic_parity_score  FLOAT,
    equal_opportunity_score   FLOAT,
    created_at                DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at               DATETIME,
    updated_at                DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (resume_id)   REFERENCES resumes(id) ON DELETE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES users(id)   ON DELETE SET NULL,
    INDEX idx_screening_overall   (overall_score),
    INDEX idx_screening_recommendation (recommendation)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Audit Logs (append-only) ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_logs (
    id          VARCHAR(36)  PRIMARY KEY,
    resume_id   VARCHAR(36),
    user_id     VARCHAR(36),
    action      VARCHAR(100) NOT NULL,
    details     JSON,
    ip_address  VARCHAR(45),
    user_agent  VARCHAR(500),
    timestamp   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id)   REFERENCES users(id)   ON DELETE SET NULL,
    INDEX idx_audit_resume_id (resume_id),
    INDEX idx_audit_user_id   (user_id),
    INDEX idx_audit_action    (action),
    INDEX idx_audit_timestamp (timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Views ──────────────────────────────────────────────────────────────────

-- Safe view for reviewers (no PII columns)
CREATE OR REPLACE VIEW v_resumes_safe AS
    SELECT
        r.id,
        r.job_posting_id,
        j.title              AS job_title,
        j.department,
        r.anonymized_content,
        r.anonymized_metadata,
        r.bias_score,
        r.bias_flags,
        r.status,
        r.created_at,
        r.anonymized_at
    FROM resumes r
    JOIN job_postings j ON j.id = r.job_posting_id;

-- Analytics view
CREATE OR REPLACE VIEW v_screening_overview AS
    SELECT
        jp.id            AS job_id,
        jp.title,
        COUNT(r.id)      AS total_resumes,
        AVG(r.bias_score) AS avg_bias,
        COUNT(CASE WHEN r.status = 'shortlisted' THEN 1 END) AS shortlisted,
        COUNT(CASE WHEN r.status = 'rejected'    THEN 1 END) AS rejected,
        AVG(sr.overall_score)    AS avg_score,
        AVG(sr.skill_match_score) AS avg_skill_match
    FROM job_postings jp
    LEFT JOIN resumes          r  ON r.job_posting_id  = jp.id
    LEFT JOIN screening_results sr ON sr.resume_id     = r.id
    GROUP BY jp.id, jp.title;

COMMIT;
