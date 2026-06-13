"""
title_trajectory — Layer 2, LLM.
Code: Pass parsed title history + JD title.
LLM: Judge arc against the rubric.
"""
import logging
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

logger = logging.getLogger(__name__)

RUBRIC = """10 = This role is the natural next step in the title arc.
7  = Plausible; a slight stretch up or sideways.
4  = Lateral or unclear arc; no momentum toward this role.
1  = Divergent; career points elsewhere."""


class TitleTrajectoryScorer(BaseScorer):
    param_id = ParameterId.TITLE_TRAJECTORY

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}

        # Extract title history from resume
        titles = resume.titles if resume.titles else self._fallback_titles(resume)
        signals["resume_titles"] = titles[:10]

        # Extract JD title
        jd_title = self._extract_jd_title(jd)
        signals["jd_title"] = jd_title

        if not self.llm_client:
            return self._build_result(
                5,
                "Title trajectory requires LLM evaluation. Defaulting to neutral score.",
                signals,
            )

        try:
            if titles:
                title_history = "\n".join(f"- {t}" for t in titles)
            else:
                # Parser found no titles — never penalize the candidate for our
                # extraction gap. Give the LLM the experience section so it can
                # infer the title history itself.
                exp_excerpt = (
                    resume.sections.get("experience") or resume.raw_text
                )[:2500]
                title_history = (
                    "Titles were not pre-parsed. Infer the title history from this "
                    f"experience section:\n{exp_excerpt}"
                )

            prompt = (
                f"You are evaluating a candidate's career title trajectory against a target role.\n\n"
                f"RUBRIC:\n{RUBRIC}\n\n"
                f"CANDIDATE'S TITLE HISTORY (most recent first, if discernible):\n{title_history}\n\n"
                f"TARGET ROLE TITLE: {jd_title}\n\n"
                f"TARGET JD CONTEXT:\n{jd[:1500]}\n\n"
                f"Judge whether the target role is a natural next step in this candidate's career arc. "
                f"Consider: progression direction, function alignment, seniority trajectory. "
                f"Return JSON: {{\"score\": <int 0-10>, \"justification\": \"<string>\"}}"
            )

            result = self.llm_client.score(prompt)
            score_val = max(0, min(10, result["score"]))
            signals["llm_score"] = score_val

            return self._build_result(score_val, result["justification"], signals)
        except Exception as e:
            logger.error(f"LLM scoring failed for title_trajectory: {e}")
            raise

    @staticmethod
    def _extract_jd_title(jd: str) -> str:
        """Extract the job title from the JD (usually first line or prominent)."""
        lines = jd.strip().split("\n")
        for line in lines[:5]:
            stripped = line.strip()
            if stripped and len(stripped.split()) <= 10:
                return stripped
        return lines[0].strip() if lines else "Unknown"

    @staticmethod
    def _fallback_titles(resume: ResumeData) -> list[str]:
        """If no titles extracted by parser, try harder."""
        exp_text = resume.sections.get("experience", resume.raw_text[:3000])
        title_keywords = [
            "engineer", "developer", "manager", "director", "analyst",
            "designer", "architect", "lead", "head", "consultant",
            "specialist", "coordinator", "associate", "intern", "founder",
        ]
        titles = []
        for line in exp_text.split("\n"):
            stripped = line.strip().lower()
            if any(kw in stripped for kw in title_keywords) and len(stripped.split()) <= 8:
                titles.append(line.strip())
        return titles
