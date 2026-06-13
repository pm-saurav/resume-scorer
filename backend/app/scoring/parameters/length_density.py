"""
length_density — Layer 1, DETERMINISTIC.
Infer YoE → expected page count (1 page <5yr, 2 pages senior, penalty beyond).
Combine page count + words-per-page + whitespace ratio.
Penalize crammed (>700 wpp) AND sparse.
"""
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult


class LengthDensityScorer(BaseScorer):
    param_id = ParameterId.LENGTH_DENSITY

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}

        # Infer years of experience from resume text
        yoe = self._infer_yoe(resume)
        signals["inferred_yoe"] = yoe

        # Expected page count based on YoE
        if yoe < 5:
            expected_pages = 1
        elif yoe < 15:
            expected_pages = 2
        else:
            expected_pages = 2  # even very senior, 2 is ideal; 3 is tolerable
        signals["expected_pages"] = expected_pages
        signals["actual_pages"] = resume.page_count

        # Words per page
        wpp = resume.word_count / max(1, resume.page_count)
        signals["words_per_page"] = round(wpp)
        signals["total_words"] = resume.word_count

        # Whitespace ratio estimate (chars vs expected for page count)
        # A typical well-formatted page has 400-600 words
        expected_wpp_ideal = 500

        # --- Scoring ---
        score = 10.0

        # Page count penalty
        page_diff = abs(resume.page_count - expected_pages)
        if page_diff == 0:
            pass  # perfect
        elif page_diff == 1:
            score -= 1.5
        elif page_diff == 2:
            score -= 3.0
        else:
            score -= 4.0

        # Extra penalty for >3 pages regardless of YoE
        if resume.page_count > 3:
            score -= 2.0

        # Density penalties
        density_penalty = 0.0
        if wpp > 700:
            density_penalty = min(3.0, (wpp - 700) / 100)
            signals["density_issue"] = "crammed"
        elif wpp < 250:
            density_penalty = min(3.0, (250 - wpp) / 100)
            signals["density_issue"] = "sparse"
        else:
            signals["density_issue"] = "good"
        score -= density_penalty

        score = max(0, min(10, round(score)))

        # Justification — only flag issues that actually cost points, so the
        # text never contradicts the score (e.g. 10/10 with a "sparse" complaint).
        issues = []
        if page_diff > 0:
            issues.append(
                f"{resume.page_count} page(s) for ~{yoe} years experience "
                f"(expected {expected_pages})"
            )
        if density_penalty >= 0.5:
            if wpp > 700:
                issues.append(f"text is crammed at {round(wpp)} words/page")
            else:
                issues.append(f"content is sparse at {round(wpp)} words/page")

        if issues:
            justification = f"{'; '.join(issues)}.".capitalize()
        else:
            justification = (
                f"Good length ({resume.page_count} page(s), {round(wpp)} words/page) "
                f"for ~{yoe} years of experience."
            )

        return self._build_result(score, justification, signals)

    @staticmethod
    def _infer_yoe(resume: ResumeData) -> int:
        """
        Heuristic YoE inference from resume text.
        Looks for year ranges in experience section or full text.
        """
        text = resume.sections.get("experience", resume.raw_text)

        # Find all 4-digit years
        years = [int(y) for y in re.findall(r"\b(19\d{2}|20[0-2]\d)\b", text)]

        if len(years) >= 2:
            span = max(years) - min(years)
            return max(0, span)

        # Fallback: look for explicit YoE mentions
        yoe_match = re.search(
            r"(\d{1,2})\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience|exp)",
            text,
            re.IGNORECASE,
        )
        if yoe_match:
            return int(yoe_match.group(1))

        # Default guess based on page count
        return resume.page_count * 4
