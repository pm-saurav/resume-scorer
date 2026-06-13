"""
experience_relevance — Layer 2, HYBRID.
Code: Deterministic keyword-overlap prior between JD and experience bullets.
LLM: Judge domain/function overlap against the rubric. Overlap informs, rubric decides.
"""
import logging
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

logger = logging.getLogger(__name__)

RUBRIC = """10 = Same domain AND same function as the JD.
7  = Same function in an adjacent domain, OR same domain in an adjacent function.
4  = Adjacent on both; transferable but not direct.
1  = Unrelated."""

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "with", "of", "to", "in", "on",
    "at", "by", "is", "are", "be", "as", "we", "you", "our", "your", "will",
    "this", "that", "have", "has", "from", "their", "they", "it", "its",
}


class ExperienceRelevanceScorer(BaseScorer):
    param_id = ParameterId.EXPERIENCE_RELEVANCE

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}

        # Deterministic prior: content-word overlap between JD and experience
        overlap = self._keyword_overlap(resume, jd)
        signals["keyword_overlap"] = round(overlap, 3)

        if overlap >= 0.35:
            overlap_prior = 8
        elif overlap >= 0.25:
            overlap_prior = 6
        elif overlap >= 0.15:
            overlap_prior = 4
        else:
            overlap_prior = 2
        signals["overlap_prior"] = overlap_prior

        # LLM judges domain/function overlap against the rubric
        if self.llm_client:
            try:
                experience_text = resume.sections.get("experience", "")[:3000]
                if not experience_text:
                    experience_text = resume.raw_text[:3000]

                prompt = (
                    f"You are evaluating how relevant a candidate's experience is to a target role.\n\n"
                    f"RUBRIC:\n{RUBRIC}\n\n"
                    f"A keyword-overlap prior suggests ~{overlap_prior}/10. Use this only as a "
                    f"starting signal — your rubric-based judgment takes precedence.\n\n"
                    f"TARGET JD:\n{jd[:2000]}\n\n"
                    f"CANDIDATE EXPERIENCE:\n{experience_text}\n\n"
                    f"Judge the domain and function overlap."
                )

                result = self.llm_client.score(prompt)
                score_val = max(0, min(10, result["score"]))
                signals["llm_score"] = score_val

                return self._build_result(score_val, result["justification"], signals)
            except Exception as e:
                logger.warning(f"LLM scoring failed for experience_relevance: {e}")

        # Fallback to deterministic prior
        justification = (
            f"Keyword overlap with JD is {overlap:.0%}. "
            f"{'Strong alignment.' if overlap_prior >= 6 else 'Consider highlighting transferable skills.'}"
        )
        return self._build_result(overlap_prior, justification, signals)

    @staticmethod
    def _keyword_overlap(resume: ResumeData, jd: str) -> float:
        """Fraction of distinct JD content words that appear in the experience text."""
        def words(text: str) -> set[str]:
            tokens = re.findall(r"[a-z][a-z+#.\-]{2,}", text.lower())
            return {t for t in tokens if t not in STOPWORDS}

        jd_words = words(jd)
        if not jd_words:
            return 0.0
        exp_text = resume.sections.get("experience", "") or resume.raw_text
        exp_words = words(exp_text)
        return len(jd_words & exp_words) / len(jd_words)
