"""
keyword_match — Layer 2, HYBRID.
Code: Match JD's normalized skill list against resume via taxonomy + direct text match.
Score = weighted coverage: required (heavy) vs nice-to-have (light).
LLM: (Once per run) extract JD skills — done by orchestrator, passed via kwargs.
For skills not found by direct match, a single LLM call judges whether the
resume evidences them under a different name (synonym/equivalent resolution).
"""
import logging
import re
from typing import Any

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult
from app.scoring.utils.skill_taxonomy import normalize_skills

logger = logging.getLogger(__name__)

# Weights for coverage scoring
REQUIRED_WEIGHT = 0.75
NICE_TO_HAVE_WEIGHT = 0.25

SYNONYM_SCHEMA = {
    "type": "object",
    "properties": {
        "evidenced": {
            "type": "array",
            "items": {"type": "string"},
        }
    },
    "required": ["evidenced"],
    "additionalProperties": False,
}


class KeywordMatchScorer(BaseScorer):
    param_id = ParameterId.KEYWORD_MATCH

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}

        # Get JD skills from orchestrator (extracted once per run)
        jd_skills = kwargs.get("jd_skills", {})
        required_raw = jd_skills.get("required", [])
        nice_raw = jd_skills.get("nice_to_have", [])

        if not required_raw and not nice_raw:
            return self._build_result(
                5,
                "Could not extract skills from the JD. Score may be unreliable.",
                {"jd_skills_required": [], "jd_skills_nice": []},
            )

        # Normalize all skills
        required = normalize_skills(required_raw)
        nice = normalize_skills(nice_raw)
        resume_text_lower = resume.raw_text.lower()

        signals["jd_skills_required"] = required
        signals["jd_skills_nice"] = nice

        # Phase 1: Direct text matching (taxonomy-normalized)
        req_matched_direct = [s for s in required if self._text_match(s, resume_text_lower)]
        req_unmatched = [s for s in required if s not in req_matched_direct]
        nice_matched_direct = [s for s in nice if self._text_match(s, resume_text_lower)]
        nice_unmatched = [s for s in nice if s not in nice_matched_direct]

        # Phase 2: LLM synonym/equivalence resolution for unmatched skills
        req_matched_llm: list[str] = []
        nice_matched_llm: list[str] = []

        all_unmatched = req_unmatched + nice_unmatched
        if all_unmatched and self.llm_client:
            try:
                skill_list = "\n".join(f"- {s}" for s in all_unmatched)
                prompt = (
                    "For each skill below, decide whether the resume demonstrates it, "
                    "possibly under a different name or via an equivalent technology "
                    "(e.g. 'PyTorch' evidences 'deep learning frameworks'). "
                    "Return only the skills that ARE evidenced.\n"
                    "Return JSON: {\"evidenced\": [\"skill\", ...]}\n\n"
                    f"SKILLS:\n{skill_list}\n\n"
                    f"RESUME:\n{self._relevant_resume_text(resume)}"
                )
                result = self.llm_client.generate(prompt, schema=SYNONYM_SCHEMA)
                evidenced = {s.strip().lower() for s in result.get("evidenced", [])}
                req_matched_llm = [s for s in req_unmatched if s in evidenced]
                nice_matched_llm = [s for s in nice_unmatched if s in evidenced]
            except Exception as e:
                logger.warning(f"LLM synonym matching failed: {e}")

        # Compute coverage
        total_req = len(required)
        total_nice = len(nice)
        req_matched = len(req_matched_direct) + len(req_matched_llm)
        nice_matched = len(nice_matched_direct) + len(nice_matched_llm)

        req_coverage = req_matched / max(1, total_req)
        nice_coverage = nice_matched / max(1, total_nice)

        # Weighted score
        if total_req == 0 and total_nice == 0:
            weighted = 0.5
        elif total_req == 0:
            weighted = nice_coverage
        elif total_nice == 0:
            weighted = req_coverage
        else:
            weighted = req_coverage * REQUIRED_WEIGHT + nice_coverage * NICE_TO_HAVE_WEIGHT

        score_val = max(0, min(10, round(weighted * 10)))

        missing_req = [s for s in req_unmatched if s not in req_matched_llm]
        signals["required_matched_direct"] = req_matched_direct
        signals["required_matched_llm"] = req_matched_llm
        signals["required_unmatched"] = missing_req
        signals["nice_matched_direct"] = nice_matched_direct
        signals["nice_matched_llm"] = nice_matched_llm
        signals["nice_unmatched"] = [s for s in nice_unmatched if s not in nice_matched_llm]
        signals["required_coverage"] = round(req_coverage, 3)
        signals["nice_coverage"] = round(nice_coverage, 3)
        signals["weighted_coverage"] = round(weighted, 3)

        # Justification (concise)
        justification = f"Matched {req_matched}/{total_req} required skills."
        if total_nice > 0:
            justification += f" Nice-to-have: {nice_matched}/{total_nice}."
        if missing_req:
            justification += f" Missing: {', '.join(missing_req[:3])}."

        return self._build_result(score_val, justification, signals)

    @staticmethod
    def _relevant_resume_text(resume: ResumeData, cap: int = 5000) -> str:
        """
        Skill-bearing sections first (skills, experience, summary, projects),
        then the rest — so a flat [:N] cut never drops the skills section.
        """
        parts = []
        for name in ("skills", "experience", "summary", "projects", "certifications"):
            content = resume.sections.get(name)
            if content:
                parts.append(f"{name.upper()}:\n{content}")
        text = "\n\n".join(parts) if parts else resume.raw_text
        return text[:cap]

    @staticmethod
    def _text_match(skill: str, text: str) -> bool:
        """
        Check if a normalized skill appears in the resume text.
        Clustered skills like "hugging face (transformers, peft, trl)" or
        "vllm/tgi/sglang inference serving" match if ANY constituent term hits.
        """
        terms = [skill]
        # Break cluster notation into individual terms
        terms.extend(re.split(r"[(),/]", skill))
        for term in terms:
            term = term.strip()
            if len(term) < 2:
                continue
            if term in text or re.search(r"\b" + re.escape(term) + r"\b", text):
                return True
        return False
