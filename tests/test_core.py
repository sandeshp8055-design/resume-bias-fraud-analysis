"""
tests/test_anonymizer.py + tests/test_bias_scorer.py

Unit tests for core bias reduction utilities.
Run with: pytest tests/ -v
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app.utils.anonymizer import ResumeAnonymizer
from app.utils.bias_scorer import BiasScorer


# ── Anonymizer Tests ──────────────────────────────────────────────────────

class TestResumeAnonymizer:

    @pytest.fixture
    def anonymizer(self):
        return ResumeAnonymizer()

    SAMPLE_RESUME = """
    John Smith
    johndoe@example.com | +1-555-123-4567
    123 Main Street, New York, NY 10001

    DOB: 15/03/1990
    Gender: Male
    Marital Status: Married
    Nationality: American

    SUMMARY
    He is a software engineer with 5 years of experience.
    John is passionate about Python and machine learning.

    SKILLS
    Python, Django, Flask, MySQL, Docker, AWS, REST API

    EXPERIENCE
    Senior Developer | TechCorp (2020-2023)
    Led backend team. Built microservices with Python and Docker.

    EDUCATION
    B.Tech in Computer Science | MIT
    """

    def test_email_removed(self, anonymizer):
        text, _, _ = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert "johndoe@example.com" not in text
        assert "[EMAIL_REDACTED]" in text

    def test_phone_removed(self, anonymizer):
        text, _, _ = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert "+1-555-123-4567" not in text
        assert "[PHONE_REDACTED]" in text

    def test_gender_removed(self, anonymizer):
        text, _, report = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert "Gender: Male" not in text
        assert report.gender_markers_removed > 0

    def test_dob_removed(self, anonymizer):
        text, _, report = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert "15/03/1990" not in text

    def test_marital_status_removed(self, anonymizer):
        text, _, report = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert "Married" not in text.split("EXPERIENCE")[0]  # Check before work experience section

    def test_skills_extracted(self, anonymizer):
        _, metadata, _ = anonymizer.anonymize(self.SAMPLE_RESUME)
        skills = metadata.get("detected_skills", [])
        assert "python" in skills
        assert "flask" in skills
        assert "mysql" in skills

    def test_education_extracted(self, anonymizer):
        _, metadata, _ = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert metadata.get("education_level") == "Bachelors"

    def test_experience_extracted(self, anonymizer):
        _, metadata, _ = anonymizer.anonymize(self.SAMPLE_RESUME)
        # Should detect "5 years of experience"
        assert metadata.get("estimated_experience_years") == 5

    def test_report_tracks_replacements(self, anonymizer):
        _, _, report = anonymizer.anonymize(self.SAMPLE_RESUME)
        assert report.total_replacements > 0

    def test_empty_text_raises(self, anonymizer):
        with pytest.raises(ValueError):
            anonymizer.anonymize("")

    def test_whitespace_only_raises(self, anonymizer):
        with pytest.raises(ValueError):
            anonymizer.anonymize("   ")

    def test_clean_resume_minimal_changes(self, anonymizer):
        """A skills-only resume should survive mostly intact."""
        clean = """
        SKILLS
        Python, Django, Flask, MySQL, Docker, AWS

        EXPERIENCE
        5 years of backend development

        EDUCATION
        Masters in Computer Science
        """
        text, metadata, report = anonymizer.anonymize(clean)
        assert "python" in metadata.get("detected_skills", [])
        assert metadata.get("education_level") == "Masters"


# ── Bias Scorer Tests ─────────────────────────────────────────────────────

class TestBiasScorer:

    @pytest.fixture
    def scorer(self):
        return BiasScorer()

    def test_clean_resume_low_score(self, scorer):
        """Anonymized resume with no PII should score low."""
        clean = """
        CANDIDATE seeks Python developer role.

        SKILLS: Python, Django, MySQL, Docker, AWS

        EXPERIENCE: 5 years backend development, REST APIs, microservices

        EDUCATION: Masters in Computer Science
        """
        result = scorer.score_resume(clean)
        assert result.score < 0.30, f"Expected low score, got {result.score}"

    def test_pii_leakage_raises_score(self, scorer):
        """Resume with PII leakage should score high."""
        leaky = """
        Mr. John candidate
        He is a developer. His team loved him.
        DOB: 1990
        Gender: Male
        Skills: Python, SQL
        """
        result = scorer.score_resume(leaky)
        assert result.score > 0.30
        categories = [f.category for f in result.flags]
        assert "pii_leakage" in categories or "gender" in categories

    def test_biased_job_description(self, scorer):
        """JD with masculine-coded language should flag."""
        biased_jd = """
        We are looking for a rockstar developer who is aggressive and dominant
        in their field. Must be a ninja coder. Young team, digital native preferred.
        Culture fit is important. We do beer fridays.
        """
        result = scorer.score_job_description(biased_jd)
        assert result.score > 0.20
        assert len(result.flags) > 0

    def test_clean_jd_low_score(self, scorer):
        """Neutral job description should score low."""
        neutral_jd = """
        We are looking for a skilled Python developer.
        Requirements: 3+ years experience, strong SQL skills.
        You will work on backend systems and APIs.
        We value collaboration, technical excellence, and continuous learning.
        """
        result = scorer.score_job_description(neutral_jd)
        assert result.score < 0.30

    def test_score_between_0_and_1(self, scorer):
        for text in ["hello", "a" * 10000, "Mr. She He His"]:
            result = scorer.score_resume(text)
            assert 0.0 <= result.score <= 1.0

    def test_result_has_recommendation(self, scorer):
        result = scorer.score_resume("Python developer, 5 years exp")
        assert result.recommendation
        assert len(result.recommendation) > 5

    def test_high_bias_recommendation_fails(self, scorer):
        very_biased = """
        Mr. John Smith - he/him
        Gender: Male, Age: 28, Married
        Ethnicity: Caucasian
        Religion: Christian
        He is a rockstar ninja developer.
        """
        result = scorer.score_resume(very_biased)
        assert "FAIL" in result.recommendation or "CAUTION" in result.recommendation


# ── Integration Test: Full Pipeline ──────────────────────────────────────

class TestFullPipeline:
    """Anonymize → Score pipeline integration test."""

    def test_end_to_end(self):
        anonymizer = ResumeAnonymizer()
        scorer = BiasScorer()

        raw = """
        Jane Doe | jane.doe@email.com | 555-987-6543
        DOB: 1988 | Gender: Female | Nationality: Indian

        Software Engineer with 7 years of experience.

        SKILLS: Python, React, PostgreSQL, AWS, Docker, Kubernetes

        WORK: Lead Engineer at FinTech Inc (2018-2024)
        Designed microservices architecture. Built REST APIs.

        EDUCATION: B.Tech Computer Science
        """

        # Step 1: Anonymize
        anon_text, metadata, report = anonymizer.anonymize(raw)

        assert "jane.doe@email.com" not in anon_text
        assert "555-987-6543" not in anon_text
        assert report.name_removed or report.contact_info_removed > 0

        # Step 2: Score anonymized text
        result = scorer.score_resume(anon_text)

        assert 0 <= result.score <= 1
        assert "python" in metadata.get("detected_skills", [])
        assert metadata.get("education_level") == "Bachelors"

        print(f"\n✓ Pipeline complete | Bias score: {result.score:.3f} | "
              f"Skills: {metadata['detected_skills']} | "
              f"Recommendation: {result.recommendation}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
