# Bias Reduction Module
## Blind Screening + Fair Algorithm Scoring

**Tech Stack:** Python · Flask REST APIs · MySQL · SQLAlchemy

---

## Architecture Overview

```
┌────────────────────────────────────────────────────────────────┐
│                     Flask REST API Layer                        │
│  /api/v1/resumes  |  /api/v1/screening  |  /api/v1/analytics   │
└──────────────────────────────┬─────────────────────────────────┘
                               │
                    ┌──────────▼──────────┐
                    │   ResumeService      │  (Orchestration)
                    └──────────┬──────────┘
               ┌───────────────┼───────────────┐
               ▼               ▼               ▼
    ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
    │  Anonymizer  │  │ BiasScorer   │  │  AuditLogger │
    │ (PII Strip)  │  │ (Merit Only) │  │ (Compliance) │
    └──────────────┘  └──────────────┘  └──────────────┘
               │               │               │
               └───────────────┼───────────────┘
                               ▼
                    ┌──────────────────┐
                    │    MySQL DB       │
                    │ resumes           │
                    │ anonymized_resumes│
                    │ bias_scores       │
                    │ audit_logs        │
                    │ fairness_reports  │
                    └──────────────────┘
```

## Key Features

### 1. Blind Screening (ResumeAnonymizer)
Strips **10 PII categories** before any human/algorithm sees the resume:

| PII Type        | Input                         | Output               |
|-----------------|-------------------------------|----------------------|
| Name            | `John Smith`                  | `[CANDIDATE]`        |
| Email           | `john@gmail.com`              | `[EMAIL_REDACTED]`   |
| Phone           | `+91 98765 43210`             | `[PHONE_REDACTED]`   |
| Age / DOB       | `Age: 28`, `15/08/1995`       | `[AGE_REDACTED]`     |
| Gender          | `Gender: Male`, `He/She`      | `[GENDER_REDACTED]` / `they` |
| LinkedIn        | `linkedin.com/in/john`        | `[PROFILE_REDACTED]` |
| Address         | `123 MG Road, Bengaluru`      | `[ADDRESS_REDACTED]` |
| National ID     | `1234 5678 9012`              | `[ID_REDACTED]`      |
| Marital Status  | `Married`                     | `[PERSONAL_INFO_REDACTED]` |
| Nationality     | `Nationality: Indian`         | `[PERSONAL_INFO_REDACTED]` |

### 2. Fair Algorithm Scorer (BiasNeutralScorer)
Merit-only dimensions — **no demographic signals used**:

| Dimension       | Weight | What it measures                    |
|-----------------|--------|-------------------------------------|
| Skill Relevance | 40%    | Keyword overlap with power skills   |
| Experience      | 30%    | Years of experience (log-scaled)    |
| Education       | 20%    | Highest degree attained             |
| Keyword Match   | 10%    | TF similarity with job description  |

### 3. Fairness Analytics (FairnessAnalyzer)
- Score distribution histogram per job role
- Disparate Impact Ratio (EEOC 4/5ths rule proxy)
- Flags high-variance batches for auditing
- Recommendations for improving equity

### 4. Compliance
- **Immutable audit log** for every action (GDPR / EEOC)
- **GDPR Article 17** delete endpoint
- **SHA-256 deduplication** prevents re-submission
- **Rate limiting** on all sensitive endpoints

---

## API Reference

### Submit Resume
```
POST /api/v1/resumes/submit
Content-Type: application/json

{
  "text": "<full resume text>",
  "file_name": "resume.pdf",
  "job_role": "Software Engineer",
  "job_description": "<JD text for contextual scoring>",
  "submitted_by": "recruiter_01"
}

→ 201 Created
{
  "resume_id": "uuid",
  "anonymized_resume_id": "uuid",
  "status": "processed",
  "pii_removed": ["EMAIL", "PHONE", "NAME"],
  "score": { "overall_score": 82.5, "dimensions": {...} }
}
```

### Get Anonymized Version
```
GET /api/v1/resumes/{id}/anonymized
→ { "anonymized_text": "...", "pii_detected": {...} }
```

### Compare Candidates
```
GET /api/v1/screening/compare?job_role=Software+Engineer
→ Ranked list of anonymous candidates by merit score
```

### Fairness Report
```
GET /api/v1/analytics/fairness?job_role=Software+Engineer
→ { "avg_score", "disparate_impact_ratio", "passes_fairness_threshold", ... }
```

### Dashboard Summary
```
GET /api/v1/analytics/summary
→ { "resumes": {...}, "pii_removed_totals": {...}, ... }
```

---

## Setup

### 1. Database
```sql
mysql -u root -p < migrations/schema.sql
```

### 2. Environment
```bash
cp .env.example .env
# Edit .env with your DB credentials and secret key
```

### 3. Run (Development)
```bash
pip install -r requirements.txt
python run.py
```

### 4. Run (Production)
```bash
gunicorn "run:app" \
  --workers 4 \
  --bind 0.0.0.0:5000 \
  --timeout 60 \
  --access-logfile - \
  --error-logfile -
```

### 5. Tests
```bash
pytest tests/ -v
```

---

## File Structure
```
bias_reduction/
├── app/
│   ├── __init__.py              # App factory (Flask)
│   ├── models/
│   │   └── models.py            # SQLAlchemy ORM models
│   ├── routes/
│   │   ├── resume_routes.py     # Resume CRUD + pipeline
│   │   ├── screening_routes.py  # Batch processing + comparison
│   │   └── analytics_routes.py  # Fairness reports + dashboard
│   ├── services/
│   │   └── resume_service.py    # Business logic orchestration
│   └── utils/
│       ├── anonymizer.py        # Blind screening engine
│       ├── bias_scorer.py       # Fair algorithm scorer
│       └── validators.py        # Input validation
├── config/
│   └── config.py                # Multi-environment config
├── migrations/
│   └── schema.sql               # MySQL DDL
├── tests/
│   ├── test_anonymizer.py       # Anonymizer unit tests
│   └── test_bias_scorer.py      # Scorer + fairness tests
├── run.py                       # Entrypoint
├── requirements.txt
└── .env.example
```
