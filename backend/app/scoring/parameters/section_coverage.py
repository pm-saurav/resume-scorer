"""
section_coverage — Layer 1, DETERMINISTIC.
Checklist presence: contact, summary, experience, skills, education.
Partial credit for present-but-thin (e.g. experience entries missing dates).
10 = all present & complete.
"""
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

# Required sections and their weight (out of 2 points each = 10 total)
REQUIRED_SECTIONS = {
    "contact": 2.0,
    "summary": 2.0,
    "experience": 2.0,
    "skills": 2.0,
    "education": 2.0,
}

# Minimum content thresholds for "complete" vs "thin"
MIN_CONTENT_WORDS = {
    "contact": 3,      # at least email + phone + something
    "summary": 15,     # a meaningful summary
    "experience": 30,  # at least one entry with detail
    "skills": 5,       # a reasonable skill list
    "education": 5,    # at least one degree
}


class SectionCoverageScorer(BaseScorer):
    param_id = ParameterId.SECTION_COVERAGE

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}
        total_score = 0.0

        section_details = {}

        for section, max_points in REQUIRED_SECTIONS.items():
            content = resume.sections.get(section, "")
            word_count = len(content.split()) if content else 0
            min_words = MIN_CONTENT_WORDS[section]

            if not content:
                status = "missing"
                points = 0.0
            elif word_count < min_words:
                status = "thin"
                points = max_points * 0.5  # partial credit
            else:
                # Additional completeness checks
                completeness = self._check_completeness(section, content)
                if completeness >= 0.8:
                    status = "complete"
                    points = max_points
                else:
                    status = "incomplete"
                    points = max_points * 0.7

            section_details[section] = {
                "status": status,
                "word_count": word_count,
                "points": points,
            }
            total_score += points

        signals["section_details"] = section_details
        score = max(0, min(10, round(total_score)))

        # Build justification
        missing = [s for s, d in section_details.items() if d["status"] == "missing"]
        thin = [s for s, d in section_details.items() if d["status"] == "thin"]
        incomplete = [s for s, d in section_details.items() if d["status"] == "incomplete"]

        parts = []
        if missing:
            parts.append(f"missing sections: {', '.join(missing)}")
        if thin:
            parts.append(f"too brief: {', '.join(thin)}")
        if incomplete:
            parts.append(f"could use more detail: {', '.join(incomplete)}")

        if parts:
            justification = f"{'; '.join(parts)}.".capitalize()
        else:
            justification = "All key sections (contact, summary, experience, skills, education) present and well-populated."

        return self._build_result(score, justification, signals)

    @staticmethod
    def _check_completeness(section: str, content: str) -> float:
        """Return 0–1 completeness score for section-specific quality checks."""
        if section == "contact":
            checks = [
                bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", content)),  # email
                bool(re.search(r"[\+]?[\d\s\-\(\)]{10,15}", content)),  # phone
            ]
            return sum(checks) / len(checks)

        elif section == "experience":
            checks = [
                bool(re.search(r"\b(19|20)\d{2}\b", content)),  # has dates
                len(content.split("\n")) >= 3,  # multiple lines
                bool(re.search(r"[•·▪▸►◆○●\-–—\*]", content)),  # has bullets
            ]
            return sum(checks) / len(checks)

        elif section == "education":
            checks = [
                bool(re.search(r"(?i)(bachelor|master|b\.?tech|m\.?tech|b\.?e|m\.?e|b\.?sc|m\.?sc|mba|ph\.?d|diploma|degree)", content)),
                bool(re.search(r"\b(19|20)\d{2}\b", content)),  # graduation year
            ]
            return sum(checks) / len(checks)

        # Default: if it has enough content, it's complete
        return 1.0
