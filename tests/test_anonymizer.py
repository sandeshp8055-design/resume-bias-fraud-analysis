"""
Unit tests for the ResumeAnonymizer.
Run with: pytest tests/ -v
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from app.utils.anonymizer import ResumeAnonymizer, AnonymizationResult


@pytest.fixture
def anonymizer():
    return ResumeAnonymizer()  # all rules enabled


SAMPLE_RESUME = """
John Smith
john.smith@gmail.com | +91 98765 43210
Age: 28 | Gender: Male | DOB: 15/08/1995
123 MG Road, Bengaluru - 560001
linkedin.com/in/johnsmith

Summary:
He is a skilled software engineer with 5 years of experience.
Proficient in Python, Flask, MySQL, and REST APIs.

Education:
B.Tech in Computer Science - 2017

Skills: Python, SQL, Machine Learning, Docker
"""


class TestAnonymizerBasic:

    def test_email_redacted(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "john.smith@gmail.com" not in result.anonymized_text
        assert "[EMAIL_REDACTED]" in result.anonymized_text
        assert result.pii_detected.get("EMAIL", 0) >= 1

    def test_phone_redacted(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "98765" not in result.anonymized_text
        assert result.pii_detected.get("PHONE", 0) >= 1

    def test_age_redacted(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "Age: 28" not in result.anonymized_text
        assert result.pii_detected.get("AGE_DOB", 0) >= 1

    def test_gender_neutralized(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "Gender: Male" not in result.anonymized_text
        # Pronoun "He" should be replaced
        assert " He " not in result.anonymized_text

    def test_linkedin_redacted(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "linkedin.com/in/johnsmith" not in result.anonymized_text
        assert result.pii_detected.get("LINKEDIN", 0) >= 1

    def test_skills_preserved(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "Python" in result.anonymized_text
        assert "MySQL" in result.anonymized_text
        assert "Machine Learning" in result.anonymized_text

    def test_experience_preserved(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "5 years of experience" in result.anonymized_text

    def test_education_preserved(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "B.Tech" in result.anonymized_text

    def test_pii_types_found_populated(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert len(result.pii_types_found) > 0

    def test_rules_applied_recorded(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert "anonymize_email" in result.rules_applied
        assert "anonymize_phone" in result.rules_applied

    def test_result_metadata(self, anonymizer):
        result = anonymizer.anonymize(SAMPLE_RESUME)
        assert result.original_length == len(SAMPLE_RESUME)
        assert result.anonymized_length > 0
        assert result.anonymized_length <= result.original_length


class TestAnonymizerConfig:

    def test_disabled_email_rule(self):
        anon = ResumeAnonymizer({"anonymize_email": False})
        result = anon.anonymize(SAMPLE_RESUME)
        assert "john.smith@gmail.com" in result.anonymized_text

    def test_disabled_phone_rule(self):
        anon = ResumeAnonymizer({"anonymize_phone": False})
        result = anon.anonymize(SAMPLE_RESUME)
        assert "98765" in result.anonymized_text

    def test_selective_rules(self):
        # Only anonymize email and phone
        cfg = {k: False for k in [
            "anonymize_name", "anonymize_age", "anonymize_gender",
            "anonymize_address", "anonymize_url", "anonymize_national_id",
            "anonymize_marital", "anonymize_nationality"
        ]}
        cfg["anonymize_email"] = True
        cfg["anonymize_phone"] = True
        anon = ResumeAnonymizer(cfg)
        result = anon.anonymize(SAMPLE_RESUME)
        assert "[EMAIL_REDACTED]" in result.anonymized_text
        assert "john.smith@gmail.com" not in result.anonymized_text
        # Name should remain
        assert "John Smith" in result.anonymized_text


class TestAnonymizerEdgeCases:

    def test_empty_text_raises(self, anonymizer):
        with pytest.raises(ValueError):
            anonymizer.anonymize("")

    def test_whitespace_only_raises(self, anonymizer):
        with pytest.raises(ValueError):
            anonymizer.anonymize("   \n  ")

    def test_no_pii_text(self, anonymizer):
        clean = "Experienced software engineer. Skilled in Python and SQL. 7 years experience. B.Tech degree."
        result = anonymizer.anonymize(clean)
        assert result.anonymized_text  # Should not crash
        assert "Python" in result.anonymized_text

    def test_multiple_emails(self, anonymizer):
        text = "Contact: a@b.com or secondary@work.org for more info."
        result = anonymizer.anonymize(text)
        assert result.pii_detected.get("EMAIL", 0) == 2
        assert "a@b.com" not in result.anonymized_text
        assert "secondary@work.org" not in result.anonymized_text
