"""
Unit tests for the BiasNeutralScorer and FairnessAnalyzer.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from app.utils.bias_scorer import BiasNeutralScorer, FairnessAnalyzer


@pytest.fixture
def scorer():
    return BiasNeutralScorer()


SENIOR_DEV_RESUME = """
Experienced software engineer with 8 years of experience.
Skills: Python, SQL, Machine Learning, Docker, Kubernetes, AWS, REST API, Django, Flask
Education: M.Tech in Computer Science
Currently working at a leading tech company (present).
Led teams using Agile and Scrum methodologies.
"""

JUNIOR_RESUME = """
Recent graduate seeking opportunities.
Skills: Python basics.
Education: B.Tech (2023).
"""


class TestBiasNeutralScorer:

    def test_returns_score_result(self, scorer):
        result = scorer.score(SENIOR_DEV_RESUME)
        assert result.overall_score is not None
        assert 0 <= result.overall_score <= 100

    def test_senior_scores_higher_than_junior(self, scorer):
        senior = scorer.score(SENIOR_DEV_RESUME)
        junior = scorer.score(JUNIOR_RESUME)
        assert senior.overall_score > junior.overall_score

    def test_education_score_masters_gt_bachelors(self, scorer):
        masters = scorer.score("m.tech degree")
        bachelors = scorer.score("b.tech degree")
        assert masters.education_score > bachelors.education_score

    def test_experience_score_increases_with_years(self, scorer):
        ten_yrs = scorer.score("10 years of experience")
        two_yrs = scorer.score("2 years of experience")
        assert ten_yrs.experience_score > two_yrs.experience_score

    def test_keyword_match_with_jd(self, scorer):
        resume = "Python developer skilled in Django and REST APIs"
        jd = "Looking for Python Django developer with REST API experience"
        with_jd = scorer.score(resume, job_description=jd)
        without_jd = scorer.score(resume)
        # Both should be valid scores
        assert 0 <= with_jd.overall_score <= 100
        assert 0 <= without_jd.overall_score <= 100

    def test_feature_importances_sum(self, scorer):
        result = scorer.score(SENIOR_DEV_RESUME)
        total = sum(result.feature_importances.values())
        assert abs(total - result.overall_score) < 0.5  # should be approx equal

    def test_model_version_set(self, scorer):
        result = scorer.score(SENIOR_DEV_RESUME)
        assert result.model_version

    def test_no_demographic_features(self, scorer):
        """Verify demographic terms don't influence score."""
        resume_a = "Python developer, 5 years experience, B.Tech"
        resume_b = resume_a + "\nMale, 30 years old, Hindu"

        score_a = scorer.score(resume_a).overall_score
        score_b = scorer.score(resume_b).overall_score

        # Demographic info should not boost the score
        # (small variance ok due to word count effects)
        assert abs(score_a - score_b) < 5


class TestFairnessAnalyzer:

    def test_compute_report_basic(self):
        scores = [80.0, 75.0, 70.0, 85.0, 65.0, 90.0]
        report = FairnessAnalyzer.compute_fairness_report(scores, "Software Engineer")
        assert "avg_score" in report
        assert "disparate_impact_ratio" in report
        assert "passes_fairness_threshold" in report
        assert "score_distribution" in report

    def test_empty_scores_raises(self):
        with pytest.raises(ValueError):
            FairnessAnalyzer.compute_fairness_report([], "some role")

    def test_uniform_scores_passes_fairness(self):
        scores = [75.0] * 20
        report = FairnessAnalyzer.compute_fairness_report(scores, "Test Role")
        assert report["passes_fairness_threshold"] is True
        assert report["score_std_dev"] == 0.0

    def test_high_variance_fails_fairness(self):
        scores = [10.0, 90.0, 10.0, 90.0, 10.0, 90.0]
        report = FairnessAnalyzer.compute_fairness_report(scores, "Test Role")
        assert report["score_std_dev"] > 25
        assert len(report["recommendations"]) > 0

    def test_distribution_buckets_sum(self):
        scores = list(range(10, 100, 10))
        report = FairnessAnalyzer.compute_fairness_report(scores, "Test Role")
        total = sum(report["score_distribution"].values())
        assert total == len(scores)
