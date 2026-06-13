"""Tests for Layer 1 deterministic scorers — zero API calls."""
import pytest
from app.scoring.base import ResumeData
from app.scoring.parameters.ats_parseability import ATSParseabilityScorer
from app.scoring.parameters.length_density import LengthDensityScorer
from app.scoring.parameters.section_coverage import SectionCoverageScorer
from app.scoring.parameters.impact_quantification import ImpactQuantificationScorer
from app.scoring.parameters.bullet_verb_quality import BulletVerbQualityScorer
from app.scoring.parameters.conciseness_clarity import ConcisenessClarityScorer


def _make_resume(**overrides) -> ResumeData:
    defaults = dict(
        raw_text="John Doe\njohn@email.com\n+91 9876543210\n\nSummary\nExperienced software engineer.\n\nExperience\nSenior Software Engineer at Acme Corp (2020-2024)\n• Built microservices handling 10K rps\n• Reduced latency by 40%\n• Led team of 5 engineers\n• Implemented CI/CD pipelines\n\nSkills\nPython, Java, AWS, Docker, Kubernetes\n\nEducation\nB.Tech Computer Science, IIT Delhi, 2016",
        pages=["page1 text"],
        page_count=1,
        word_count=80,
        bullets=[
            "Built microservices handling 10K rps",
            "Reduced latency by 40%",
            "Led team of 5 engineers",
            "Implemented CI/CD pipelines",
        ],
        sections={
            "contact": "John Doe\njohn@email.com\n+91 9876543210",
            "summary": "Experienced software engineer with 4 years of experience.",
            "experience": "Senior Software Engineer at Acme Corp (2020-2024)\n• Built microservices\n• Reduced latency by 40%",
            "skills": "Python, Java, AWS, Docker, Kubernetes",
            "education": "B.Tech Computer Science, IIT Delhi, 2016",
        },
        titles=["Senior Software Engineer"],
        metadata={
            "page_metadata": [{"page_num": 1, "table_count": 0, "has_multi_column": False, "char_count": 500, "width": 612, "height": 792}],
            "has_tables": False,
            "has_multi_column": False,
            "text_recovery_ratio": 1.0,
        },
    )
    defaults.update(overrides)
    return ResumeData(**defaults)


class TestATSParseability:
    def test_clean_resume_scores_high(self):
        resume = _make_resume()
        scorer = ATSParseabilityScorer()
        result = scorer.score(resume, "")
        assert result.score >= 8

    def test_multi_column_penalized(self):
        resume = _make_resume(
            metadata={
                "page_metadata": [{"page_num": 1, "table_count": 0, "has_multi_column": True, "char_count": 500, "width": 612, "height": 792}],
                "has_tables": False,
                "has_multi_column": True,
                "text_recovery_ratio": 1.0,
            }
        )
        scorer = ATSParseabilityScorer()
        result = scorer.score(resume, "")
        assert result.score <= 7

    def test_tables_penalized(self):
        resume = _make_resume(
            metadata={
                "page_metadata": [{"page_num": 1, "table_count": 2, "has_multi_column": False, "char_count": 500, "width": 612, "height": 792}],
                "has_tables": True,
                "has_multi_column": False,
                "text_recovery_ratio": 1.0,
            }
        )
        scorer = ATSParseabilityScorer()
        result = scorer.score(resume, "")
        assert result.score <= 8


class TestLengthDensity:
    def test_good_1_page_junior(self):
        resume = _make_resume(page_count=1, word_count=450)
        scorer = LengthDensityScorer()
        result = scorer.score(resume, "")
        assert result.score >= 7

    def test_crammed_penalized(self):
        resume = _make_resume(page_count=1, word_count=800)
        scorer = LengthDensityScorer()
        result = scorer.score(resume, "")
        assert result.score < 10


class TestSectionCoverage:
    def test_all_sections_present(self):
        resume = _make_resume()
        scorer = SectionCoverageScorer()
        result = scorer.score(resume, "")
        assert result.score >= 8

    def test_missing_sections_penalized(self):
        resume = _make_resume(sections={"experience": "Some text here for experience section"})
        scorer = SectionCoverageScorer()
        result = scorer.score(resume, "")
        assert result.score <= 4


class TestImpactQuantification:
    def test_quantified_bullets_score_high(self):
        resume = _make_resume(bullets=[
            "Reduced latency by 40%",
            "Handled 10K requests per second",
            "Saved $2M annually",
            "Led team of 12 engineers",
        ])
        scorer = ImpactQuantificationScorer()  # no llm_client = deterministic only
        result = scorer.score(resume, "")
        assert result.score >= 7

    def test_no_metrics_scores_low(self):
        resume = _make_resume(bullets=[
            "Worked on backend systems",
            "Participated in code reviews",
            "Attended team meetings",
        ])
        scorer = ImpactQuantificationScorer()
        result = scorer.score(resume, "")
        assert result.score <= 4


class TestBulletVerbQuality:
    def test_strong_verbs_score_high(self):
        resume = _make_resume(bullets=[
            "Built microservices architecture",
            "Reduced deployment time by 50%",
            "Led migration to Kubernetes",
            "Implemented automated testing",
        ])
        scorer = BulletVerbQualityScorer()
        result = scorer.score(resume, "")
        assert result.score >= 7

    def test_weak_verbs_score_low(self):
        resume = _make_resume(bullets=[
            "Responsible for maintaining servers",
            "Worked on various projects",
            "Helped with deployment",
            "Tasked with monitoring",
        ])
        scorer = BulletVerbQualityScorer()
        result = scorer.score(resume, "")
        assert result.score <= 4


class TestConcisenessClarity:
    def test_clean_writing_scores_well(self):
        resume = _make_resume()
        scorer = ConcisenessClarityScorer()
        result = scorer.score(resume, "")
        assert result.score >= 6
