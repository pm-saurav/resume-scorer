"""
§5 Orchestrator — assembles the §1 ScoringResult from 10 parameter scorers.
Maps over scorers, collects results, selects top_improvements, validates.

Performance: Layer 1 scorers run in parallel with JD skill extraction,
then Layer 2 scorers run in parallel (they need JD skills).
"""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.config import LAYER_1_IDS, LAYER_2_IDS, SCHEMA_VERSION
from app.scoring.base import BaseScorer, ResumeData
from app.scoring.llm_client import LLMClientProtocol
from app.scoring.schema import (
    Improvement,
    ParameterId,
    ParameterResult,
    ScoringMeta,
    ScoringResult,
)

logger = logging.getLogger(__name__)

# Thread pool for running sync scorers concurrently
_executor = ThreadPoolExecutor(max_workers=8)

# --- Rubric for top_improvements generation ---
TOP_IMPROVEMENTS_PROMPT = """You are a resume improvement advisor. Given the candidate's weakest scoring parameters, their resume, and the target JD, generate exactly 3 concrete improvements, highest-leverage first.

RULES:
- Each improvement must reference the candidate's actual resume content — not generic advice.
- The "fix" must be specific and actionable (e.g. "Add metrics to your top 5 bullets" with an example from THEIR resume).
- NEVER invent metric values, baselines, or numbers the candidate didn't state. When showing a rewrite that needs numbers, use placeholders the candidate fills in, e.g. "reduced latency by [X]% (from [baseline] to [result])". Only reuse numbers that appear verbatim in the resume.
- Keep "why" under 25 words and "fix" under 40 words — plain language a non-expert understands.
- If there's a tie at the boundary, break it based on which improvement is most impactful for THIS specific JD.
- Return ONLY valid JSON matching this schema:

{{"improvements": [
  {{"param_id": "<string>", "title": "<string>", "why": "<string>", "fix": "<string>"}},
  {{"param_id": "<string>", "title": "<string>", "why": "<string>", "fix": "<string>"}},
  {{"param_id": "<string>", "title": "<string>", "why": "<string>", "fix": "<string>"}}
]}}

TARGET JD:
{jd}

RESUME TEXT:
{resume_text}

WEAKEST PARAMETERS (eligible for improvement):
{eligible_params}
"""


class Orchestrator:
    """
    Runs all 10 scorers, assembles the final ScoringResult.
    Parallelizes independent work for speed.
    """

    def __init__(self, scorers: list[BaseScorer], llm_client: LLMClientProtocol):
        self.scorers = {s.param_id: s for s in scorers}
        self.llm_client = llm_client

        if len(self.scorers) != 10:
            raise ValueError(
                f"Orchestrator requires exactly 10 scorers, got {len(self.scorers)}"
            )

    async def run(self, resume: ResumeData, jd: str) -> ScoringResult:
        """
        Execute full scoring pipeline with parallelism:
        1. In parallel: Extract JD skills + run all Layer 1 scorers
        2. In parallel: Run all Layer 2 scorers (need JD skills from step 1)
        3. Generate top_improvements (single LLM call)
        4. Validate and return §1 contract
        """
        loop = asyncio.get_event_loop()

        # --- Phase 1: JD skill extraction + Layer 1 in parallel ---
        layer1_ids = [ParameterId(pid) for pid in LAYER_1_IDS]
        layer1_scorers = [self.scorers[pid] for pid in layer1_ids]

        # Launch JD extraction and all Layer 1 scorers concurrently
        jd_skills_future = loop.run_in_executor(
            _executor, self._extract_jd_skills, jd
        )
        layer1_futures = [
            loop.run_in_executor(_executor, s.score, resume, jd)
            for s in layer1_scorers
        ]

        # Await all phase 1 tasks
        phase1_results = await asyncio.gather(
            jd_skills_future, *layer1_futures, return_exceptions=True
        )

        # Check for errors
        jd_skills = phase1_results[0]
        if isinstance(jd_skills, Exception):
            logger.error(f"JD skill extraction failed: {jd_skills}")
            raise jd_skills

        layer1_results: list[ParameterResult] = []
        for i, result in enumerate(phase1_results[1:]):
            if isinstance(result, Exception):
                logger.error(f"Scorer {layer1_ids[i]} failed: {result}")
                raise result
            layer1_results.append(result)

        # --- Phase 2: Layer 2 in parallel (all need jd_skills) ---
        layer2_ids = [ParameterId(pid) for pid in LAYER_2_IDS]
        layer2_scorers = [self.scorers[pid] for pid in layer2_ids]

        layer2_futures = [
            loop.run_in_executor(
                _executor, lambda s=s: s.score(resume, jd, jd_skills=jd_skills)
            )
            for s in layer2_scorers
        ]

        layer2_raw = await asyncio.gather(*layer2_futures, return_exceptions=True)

        layer2_results: list[ParameterResult] = []
        for i, result in enumerate(layer2_raw):
            if isinstance(result, Exception):
                logger.error(f"Scorer {layer2_ids[i]} failed: {result}")
                raise result
            layer2_results.append(result)

        # --- Phase 3: Top improvements (needs all scores) ---
        all_results = layer1_results + layer2_results
        improvements = await loop.run_in_executor(
            _executor, self._generate_top_improvements, all_results, resume, jd
        )

        # --- Phase 4: Assemble and validate ---
        overall_score = sum(r.score for r in all_results)

        scoring_result = ScoringResult(
            overall_score=overall_score,
            parameters=all_results,
            top_improvements=improvements,
            meta=ScoringMeta(
                model=self.llm_client.model_name,
                jd_source="text",
                jd_skills_extracted_once=True,
                schema_version=SCHEMA_VERSION,
            ),
        )

        return scoring_result  # Pydantic validates all §1.1 invariants

    def _extract_jd_skills(self, jd: str) -> dict[str, Any]:
        """
        §4: Extract JD skills once per run, reused across Layer 2.
        Returns {required: [...], nice_to_have: [...]}.
        """
        prompt = (
            "Extract skills from this job description into two lists: "
            "required skills and nice-to-have skills.\n"
            "Rules:\n"
            "- Normalize skill names (e.g. 'JS' -> 'JavaScript').\n"
            "- CLUSTER closely related tools into ONE skill, naming the cluster by its "
            "most representative term (e.g. 'Hugging Face (transformers, peft, trl)' is "
            "one skill, not four; 'vLLM/TGI/SGLang inference serving' is one skill).\n"
            "- Keep lists focused: at most 10 required and 8 nice-to-have skills, "
            "picking the ones most central to the role.\n"
            "Return JSON: {\"required\": [\"skill1\", ...], \"nice_to_have\": [\"skill1\", ...]}\n\n"
            f"JOB DESCRIPTION:\n{jd}"
        )
        schema = {
            "type": "object",
            "properties": {
                "required": {"type": "array", "items": {"type": "string"}},
                "nice_to_have": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["required", "nice_to_have"],
            "additionalProperties": False,
        }
        try:
            result = self.llm_client.generate(prompt, schema=schema)
            return {
                "required": result.get("required", []),
                "nice_to_have": result.get("nice_to_have", []),
            }
        except Exception as e:
            logger.error(f"JD skill extraction failed: {e}")
            raise

    def _generate_top_improvements(
        self,
        results: list[ParameterResult],
        resume: ResumeData,
        jd: str,
    ) -> list[Improvement]:
        """
        §5: Deterministic selection of 3 lowest-scoring params (with boundary ties),
        then a single LLM call to generate exactly 3 improvements.
        """
        # Sort by score ascending
        sorted_results = sorted(results, key=lambda r: r.score)

        # Pick the 3 lowest; include ties at the boundary
        if len(sorted_results) < 3:
            eligible = sorted_results
        else:
            boundary_score = sorted_results[2].score
            eligible = [r for r in sorted_results if r.score <= boundary_score]

        # Format eligible params for the prompt
        eligible_text = "\n".join(
            f"- {r.id.value} (score: {r.score}/10): {r.justification}"
            for r in eligible
        )

        prompt = TOP_IMPROVEMENTS_PROMPT.format(
            jd=jd,
            resume_text=resume.raw_text[:4000],  # cap to avoid context overflow
            eligible_params=eligible_text,
        )

        schema = {
            "type": "object",
            "properties": {
                "improvements": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "param_id": {"type": "string"},
                            "title": {"type": "string"},
                            "why": {"type": "string"},
                            "fix": {"type": "string"},
                        },
                        "required": ["param_id", "title", "why", "fix"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["improvements"],
            "additionalProperties": False,
        }
        try:
            result = self.llm_client.generate(prompt, schema=schema)
            improvements_data = result.get("improvements", [])

            if len(improvements_data) != 3:
                raise ValueError(
                    f"Expected exactly 3 improvements, got {len(improvements_data)}"
                )

            return [Improvement(**imp) for imp in improvements_data]
        except Exception as e:
            logger.error(f"Top improvements generation failed: {e}")
            raise
