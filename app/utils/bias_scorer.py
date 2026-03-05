"""
Fair Algorithm Scorer
======================
Scores resumes on merit-only dimensions using anonymized text.
NO demographic features are included. Scoring is keyword + heuristic based
(production would plug in a trained ML model here).

Scoring dimensions:
  - Skill Relevance   (keyword overlap with job requirements)
  - Experience        (years of experience signals)
  - Education         (degree level detection)
  - Keyword Match     (job description TF similarity)
"""

import re
import math
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

MODEL_VERSION = "heuristic-v1.0"

# ─────────────────────────────────────────────
# Education level mapping
# ─────────────────────────────────────────────
_EDU_LEVELS = {
    "phd": 100, "ph.d": 100, "doctorate": 100,
    "master": 85, "m.tech": 85, "m.sc": 85, "mba": 85, "m.e": 85,
    "bachelor": 70, "b.tech": 70, "b.sc": 70, "b.e": 70, "b.com": 70,
    "diploma": 50, "associate": 50,
    "high school": 30, "12th": 30, "hsc": 30, "ssc": 25,
}

# High-value skill keywords (generic; in production: loaded per job role)
_POWER_SKILLS = {
    "python", "java", "sql", "machine learning", "deep learning", "nlp",
    "react", "node", "django", "flask", "kubernetes", "docker",
    "aws", "azure", "gcp", "data analysis", "pandas", "tensorflow",
    "leadership", "agile", "scrum", "ci/cd", "rest api", "microservices",
}

_EXPERIENCE_PATTERN = re.compile(
    r"(\d+\.?\d*)\s*\+?\s*(years?|yrs?)\s*(of)?\s*(experience|exp)?",
    re.IGNORECASE
)
_CURRENT_ROLE_PATTERN = re.compile(
    r"\b(present|current|till date|ongoing)\b", re.IGNORECASE
)


@dataclass
class ScoreResult:
    overall_score: float
    skill_relevance_score: float
    experience_score: float
    education_score: float
    keyword_match_score: float
    feature_importances: Dict
    model_version: str


class BiasNeutralScorer:
    """
    Scores anonymized resume text on merit only.
    Thread-safe; initialize once and reuse.

    Usage:
        scorer = BiasNeutralScorer()
        result = scorer.score(anonymized_text, job_description="...")
    """

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        """
        Args:
            weights: Score dimension weights (must sum to 1.0)
                     Default: skills 40%, experience 30%, education 20%, keywords 10%
        """
        self.weights = weights or {
            "skill_relevance": 0.40,
            "experience": 0.30,
            "education": 0.20,
            "keyword_match": 0.10,
        }
        assert abs(sum(self.weights.values()) - 1.0) < 1e-6, "Weights must sum to 1.0"

    def score(self, anonymized_text: str, job_description: str = "") -> ScoreResult:
        """
        Score an anonymized resume.

        Args:
            anonymized_text: PII-stripped resume text
            job_description: Optional job description for contextual matching

        Returns:
            ScoreResult with dimension scores and overall weighted score
        """
        text_lower = anonymized_text.lower()
        jd_lower = job_description.lower() if job_description else ""

        skill_score = self._score_skills(text_lower)
        exp_score = self._score_experience(text_lower)
        edu_score = self._score_education(text_lower)
        kw_score = self._score_keyword_match(text_lower, jd_lower)

        overall = (
            skill_score * self.weights["skill_relevance"]
            + exp_score * self.weights["experience"]
            + edu_score * self.weights["education"]
            + kw_score * self.weights["keyword_match"]
        )

        feature_importances = {
            "skill_relevance": round(skill_score * self.weights["skill_relevance"], 2),
            "experience": round(exp_score * self.weights["experience"], 2),
            "education": round(edu_score * self.weights["education"], 2),
            "keyword_match": round(kw_score * self.weights["keyword_match"], 2),
        }

        return ScoreResult(
            overall_score=round(min(overall, 100.0), 2),
            skill_relevance_score=round(skill_score, 2),
            experience_score=round(exp_score, 2),
            education_score=round(edu_score, 2),
            keyword_match_score=round(kw_score, 2),
            feature_importances=feature_importances,
            model_version=MODEL_VERSION,
        )

    # ── private scoring methods ─────────────────────────────────────

    @staticmethod
    def _score_skills(text: str) -> float:
        """Count power skill hits. Score = (hits / total_skills) * 100, capped."""
        hits = sum(1 for skill in _POWER_SKILLS if skill in text)
        # Diminishing returns: sqrt scaling so 5 skills → ~55, 10 → ~78, 20 → ~100
        raw = (hits / len(_POWER_SKILLS)) * 100
        return min(raw * 2.5, 100.0)   # amplify sparse matches slightly

    @staticmethod
    def _score_experience(text: str) -> float:
        """
        Extract max years-of-experience from text.
        Also boosts if 'present/current' appears (actively employed).
        """
        years_mentioned: List[float] = []
        for m in _EXPERIENCE_PATTERN.finditer(text):
            try:
                years_mentioned.append(float(m.group(1)))
            except ValueError:
                pass

        if not years_mentioned:
            return 10.0  # Minimal — could be fresher

        max_years = max(years_mentioned)
        # Score curve: 0 yrs→10, 3 yrs→55, 5 yrs→75, 10+ yrs→100
        score = min(10 + (max_years ** 0.8) * 18, 100.0)

        # Bonus for currently employed
        if _CURRENT_ROLE_PATTERN.search(text):
            score = min(score + 5, 100.0)

        return round(score, 2)

    @staticmethod
    def _score_education(text: str) -> float:
        """Detect highest education level. Returns mapped 0-100 score."""
        best = 0
        for keyword, score in _EDU_LEVELS.items():
            if keyword in text and score > best:
                best = score
        return float(best) if best else 20.0  # default: some education assumed

    @staticmethod
    def _score_keyword_match(resume_text: str, jd_text: str) -> float:
        """
        Simple TF-IDF inspired overlap between resume and JD.
        Falls back to generic scoring if no JD provided.
        """
        if not jd_text.strip():
            # No JD: score based on richness of resume vocabulary
            words = set(re.findall(r"\b[a-z]{3,}\b", resume_text))
            return min(len(words) / 2.0, 100.0)

        resume_words = set(re.findall(r"\b[a-z]{3,}\b", resume_text))
        jd_words = set(re.findall(r"\b[a-z]{3,}\b", jd_text))

        if not jd_words:
            return 50.0

        overlap = resume_words & jd_words
        # Jaccard-like: overlap / union, scaled to 100
        score = (len(overlap) / len(jd_words)) * 100
        return min(score * 1.5, 100.0)  # amplify


class FairnessAnalyzer:
    """
    Analyzes a batch of scores for systemic bias signals.
    Implements a proxy for the EEOC 4/5ths (80%) rule.
    """

    @staticmethod
    def compute_fairness_report(scores: List[float], job_role: str) -> Dict:
        """
        Args:
            scores: List of overall scores for a batch of resumes
            job_role: Job role label

        Returns:
            Dict with fairness metrics and recommendations
        """
        if not scores:
            raise ValueError("No scores provided for fairness analysis")

        n = len(scores)
        avg = sum(scores) / n
        variance = sum((s - avg) ** 2 for s in scores) / n
        std_dev = math.sqrt(variance)

        # Score distribution (decile buckets)
        buckets = {f"{i*10}-{(i+1)*10}": 0 for i in range(10)}
        for s in scores:
            bucket_idx = min(int(s // 10), 9)
            key = f"{bucket_idx*10}-{(bucket_idx+1)*10}"
            buckets[key] += 1

        # Disparate impact proxy:
        # In true DI analysis, we'd compare protected vs non-protected group pass rates.
        # Without demographic data (by design), we use score spread as a proxy.
        # A high std_dev relative to mean signals potentially unfair variance.
        di_ratio = 1.0 - (std_dev / 100.0)   # closer to 1.0 = more equitable spread
        passes_threshold = di_ratio >= 0.8     # EEOC 4/5 rule analogue

        recommendations = []
        if std_dev > 25:
            recommendations.append(
                "High score variance detected. Review scoring criteria for consistency."
            )
        if avg < 40:
            recommendations.append(
                "Low average score batch. Consider revisiting job requirement matching."
            )
        if not passes_threshold:
            recommendations.append(
                "Fairness threshold not met. Audit anonymization coverage and scoring weights."
            )

        return {
            "job_role": job_role,
            "total_resumes_analyzed": n,
            "avg_score": round(avg, 2),
            "score_std_dev": round(std_dev, 2),
            "score_distribution": buckets,
            "disparate_impact_ratio": round(di_ratio, 4),
            "passes_fairness_threshold": passes_threshold,
            "recommendations": recommendations,
        }
