"""
seniority_scope_fit — Layer 2, HYBRID.
Code: Extract YoE + leadership signals (team size, budget, scope words). Map JD to seniority band.
LLM: Resolve ambiguity (e.g. founder/IC hybrid). Penalize BOTH under- and over-qualification.
"""
import logging
import re
from typing import Any

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

logger = logging.getLogger(__name__)

RUBRIC = """10 = YoE and leadership scope sit squarely in the JD's band.
7  = Within one band; minor gap either direction.
4  = Off by ~2 bands (clearly under- or over-qualified).
1  = Severe mismatch."""

# Seniority bands
SENIORITY_BANDS = {
    "intern": 0,
    "junior": 1,
    "mid": 2,
    "senior": 3,
    "lead": 4,
    "staff": 4,
    "principal": 5,
    "manager": 4,
    "director": 5,
    "vp": 6,
    "cxo": 7,
}

# Keywords that suggest seniority in JD
JD_SENIORITY_PATTERNS = [
    (re.compile(r"(?i)\b(intern|internship|trainee)\b"), "intern"),
    (re.compile(r"(?i)\b(junior|entry[\s-]level|associate|fresher|0[\s-]*[\-–][\s-]*2\s*(?:years?|yrs?))\b"), "junior"),
    (re.compile(r"(?i)\b(mid[\s-]?level|2[\s-]*[\-–][\s-]*5\s*(?:years?|yrs?))\b"), "mid"),
    (re.compile(r"(?i)\b(senior|sr\.?|5[\s-]*[\-–][\s-]*(?:8|10)\s*(?:years?|yrs?))\b"), "senior"),
    (re.compile(r"(?i)\b(lead|tech\s*lead|team\s*lead|staff|principal)\b"), "lead"),
    (re.compile(r"(?i)\b(manager|engineering\s*manager|head\s*of)\b"), "manager"),
    (re.compile(r"(?i)\b(director|vp|vice\s*president|c[- ]?level|cto|ceo|coo|cfo)\b"), "director"),
]

LEADERSHIP_KEYWORDS = [
    "led", "managed", "mentored", "supervised", "directed",
    "team of", "reports", "direct reports", "team size",
    "budget", "headcount", "org", "department",
]


class SeniorityScopeFitScorer(BaseScorer):
    param_id = ParameterId.SENIORITY_SCOPE_FIT

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}

        # Extract resume seniority signals
        resume_yoe = self._extract_yoe(resume)
        leadership_score = self._extract_leadership_signals(resume)
        resume_band = self._infer_band_from_yoe(resume_yoe, leadership_score)

        signals["resume_yoe"] = resume_yoe
        signals["leadership_score"] = leadership_score
        signals["resume_band"] = resume_band

        # Extract JD seniority band
        jd_band = self._extract_jd_band(jd)
        signals["jd_band"] = jd_band

        # Compute band difference
        resume_level = SENIORITY_BANDS.get(resume_band, 2)
        jd_level = SENIORITY_BANDS.get(jd_band, 2)
        band_diff = abs(resume_level - jd_level)
        signals["band_diff"] = band_diff

        # LLM resolves ambiguity
        if self.llm_client:
            try:
                experience_text = resume.sections.get("experience", "")[:2000]
                titles = ", ".join(resume.titles[:5]) if resume.titles else "not clearly identified"

                prompt = (
                    f"You are evaluating seniority fit between a candidate and a target role.\n\n"
                    f"RUBRIC:\n{RUBRIC}\n\n"
                    f"Deterministic signals:\n"
                    f"- Candidate YoE: ~{resume_yoe} years\n"
                    f"- Candidate band (inferred): {resume_band} (level {resume_level})\n"
                    f"- JD band (inferred): {jd_band} (level {jd_level})\n"
                    f"- Band difference: {band_diff}\n"
                    f"- Leadership score: {leadership_score}/5\n"
                    f"- Titles: {titles}\n\n"
                    f"TARGET JD:\n{jd[:1500]}\n\n"
                    f"CANDIDATE EXPERIENCE:\n{experience_text}\n\n"
                    f"Resolve ambiguity (e.g. founder/IC hybrid). Penalize both under- and over-qualification. "
                    f"Return JSON: {{\"score\": <int 0-10>, \"justification\": \"<string>\"}}"
                )

                result = self.llm_client.score(prompt)
                score_val = max(0, min(10, result["score"]))
                signals["llm_score"] = score_val

                return self._build_result(score_val, result["justification"], signals)
            except Exception as e:
                logger.warning(f"LLM scoring failed for seniority_scope_fit: {e}")

        # Deterministic fallback
        if band_diff == 0:
            score_val = 10
            justification = f"Candidate (~{resume_yoe} YoE, {resume_band} level) aligns squarely with the JD's {jd_band} level."
        elif band_diff == 1:
            score_val = 7
            direction = "slightly junior" if resume_level < jd_level else "slightly senior"
            justification = f"Candidate is {direction} to the JD requirement. ~{resume_yoe} YoE as {resume_band} vs JD's {jd_band} level."
        elif band_diff == 2:
            score_val = 4
            direction = "under" if resume_level < jd_level else "over"
            justification = f"Candidate appears {direction}-qualified. {resume_band} level vs JD's {jd_band} level (gap of ~2 bands)."
        else:
            score_val = 1
            justification = f"Severe mismatch: candidate at {resume_band} level vs JD's {jd_band} level."

        return self._build_result(score_val, justification, signals)

    @staticmethod
    def _extract_yoe(resume: ResumeData) -> int:
        """Extract years of experience from resume."""
        text = resume.sections.get("experience", resume.raw_text)
        years = [int(y) for y in re.findall(r"\b(19\d{2}|20[0-2]\d)\b", text)]
        if len(years) >= 2:
            return max(0, max(years) - min(years))

        yoe_match = re.search(r"(\d{1,2})\+?\s*(?:years?|yrs?)", text, re.IGNORECASE)
        if yoe_match:
            return int(yoe_match.group(1))
        return resume.page_count * 4

    @staticmethod
    def _extract_leadership_signals(resume: ResumeData) -> int:
        """Score 0-5 based on leadership indicators in resume."""
        text = resume.raw_text.lower()
        count = sum(1 for kw in LEADERSHIP_KEYWORDS if kw in text)
        # Check for team size mentions
        team_match = re.search(r"team\s*(?:of\s*)?(\d+)", text)
        if team_match:
            count += 1
        return min(5, count)

    @staticmethod
    def _infer_band_from_yoe(yoe: int, leadership: int) -> str:
        """Map YoE + leadership to a seniority band."""
        if yoe <= 1:
            return "intern" if yoe == 0 else "junior"
        elif yoe <= 3:
            return "junior" if leadership < 2 else "mid"
        elif yoe <= 5:
            return "mid" if leadership < 2 else "senior"
        elif yoe <= 8:
            return "senior" if leadership < 3 else "lead"
        elif yoe <= 12:
            return "lead" if leadership < 4 else "manager"
        else:
            return "director" if leadership >= 4 else "lead"

    @staticmethod
    def _extract_jd_band(jd: str) -> str:
        """Infer seniority band from JD text."""
        # Check patterns from most senior to least
        for pattern, band in reversed(JD_SENIORITY_PATTERNS):
            if pattern.search(jd):
                return band
        return "mid"  # default
