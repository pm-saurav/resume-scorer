"""
§1 Output contract — Pydantic models enforcing all invariants.
This is the single source of truth for the scoring result shape.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


# --- Closed enum of parameter IDs (§1.1) ---
class ParameterId(str, Enum):
    ATS_PARSEABILITY = "ats_parseability"
    LENGTH_DENSITY = "length_density"
    SECTION_COVERAGE = "section_coverage"
    IMPACT_QUANTIFICATION = "impact_quantification"
    BULLET_VERB_QUALITY = "bullet_verb_quality"
    CONCISENESS_CLARITY = "conciseness_clarity"
    KEYWORD_MATCH = "keyword_match"
    EXPERIENCE_RELEVANCE = "experience_relevance"
    SENIORITY_SCOPE_FIT = "seniority_scope_fit"
    TITLE_TRAJECTORY = "title_trajectory"


class ScoringMethod(str, Enum):
    DETERMINISTIC = "deterministic"
    HYBRID = "hybrid"
    LLM = "llm"


# --- Per-parameter result ---
class ParameterResult(BaseModel):
    id: ParameterId
    label: str
    layer: Literal[1, 2]
    method: ScoringMethod
    score: int = Field(ge=0, le=10)
    justification: str = Field(min_length=1)
    signals: dict = Field(default_factory=dict)


# --- Top improvement item ---
class Improvement(BaseModel):
    param_id: str
    title: str
    why: str
    fix: str


# --- Scoring run metadata ---
class ScoringMeta(BaseModel):
    model: str
    jd_source: Literal["text"] = "text"
    jd_skills_extracted_once: bool = True
    schema_version: str = "1.0"


# --- Full scoring result (§1 contract) ---
class ScoringResult(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    parameters: list[ParameterResult]
    top_improvements: list[Improvement] = Field(min_length=3, max_length=3)
    meta: ScoringMeta

    @model_validator(mode="after")
    def validate_invariants(self) -> "ScoringResult":
        # §1.1: Exactly 10 parameters
        if len(self.parameters) != 10:
            raise ValueError(
                f"Expected exactly 10 parameters, got {len(self.parameters)}"
            )

        # §1.1: All IDs present, no duplicates, closed enum
        ids = [p.id for p in self.parameters]
        id_set = set(ids)
        expected = set(ParameterId)

        if len(ids) != len(id_set):
            dupes = [pid for pid in ids if ids.count(pid) > 1]
            raise ValueError(f"Duplicate parameter IDs: {set(dupes)}")

        if id_set != expected:
            missing = expected - id_set
            extra = id_set - expected
            raise ValueError(
                f"Parameter ID mismatch. Missing: {missing}, Extra: {extra}"
            )

        # §1.1: overall_score = sum of 10 parameter scores
        total = sum(p.score for p in self.parameters)
        if self.overall_score != total:
            raise ValueError(
                f"overall_score ({self.overall_score}) != sum of parameter scores ({total})"
            )

        return self


# --- Metadata for each parameter (static registry) ---
PARAMETER_META: dict[ParameterId, dict] = {
    ParameterId.ATS_PARSEABILITY: {
        "label": "Structure & ATS-parseability",
        "layer": 1,
        "method": ScoringMethod.DETERMINISTIC,
    },
    ParameterId.LENGTH_DENSITY: {
        "label": "Length & density",
        "layer": 1,
        "method": ScoringMethod.DETERMINISTIC,
    },
    ParameterId.SECTION_COVERAGE: {
        "label": "Section coverage",
        "layer": 1,
        "method": ScoringMethod.DETERMINISTIC,
    },
    ParameterId.IMPACT_QUANTIFICATION: {
        "label": "Impact & quantification",
        "layer": 1,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.BULLET_VERB_QUALITY: {
        "label": "Bullet verb quality",
        "layer": 1,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.CONCISENESS_CLARITY: {
        "label": "Conciseness & clarity",
        "layer": 1,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.KEYWORD_MATCH: {
        "label": "Keyword match",
        "layer": 2,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.EXPERIENCE_RELEVANCE: {
        "label": "Experience relevance",
        "layer": 2,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.SENIORITY_SCOPE_FIT: {
        "label": "Seniority & scope fit",
        "layer": 2,
        "method": ScoringMethod.HYBRID,
    },
    ParameterId.TITLE_TRAJECTORY: {
        "label": "Title trajectory",
        "layer": 2,
        "method": ScoringMethod.LLM,
    },
}
