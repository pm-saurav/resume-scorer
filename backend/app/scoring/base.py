"""
Base class for all parameter scorers.
Each parameter module exposes score(resume, jd) -> ParameterResult (§5).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.scoring.schema import PARAMETER_META, ParameterId, ParameterResult


@dataclass
class ResumeData:
    """Parsed resume data passed to all scorers."""
    raw_text: str
    pages: list[str]           # text per page
    page_count: int
    word_count: int
    bullets: list[str]         # extracted bullet points
    sections: dict[str, str]   # section_name -> content
    titles: list[str]          # job titles extracted
    metadata: dict[str, Any] = None  # parser-level signals (columns, tables, etc.)

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class BaseScorer(ABC):
    """
    All 10 parameter scorers inherit from this.
    Deterministic scorers ignore llm_client entirely.
    """

    param_id: ParameterId

    def __init__(self, llm_client=None):
        self.llm_client = llm_client

    @abstractmethod
    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        """Score this parameter. kwargs carries shared data like jd_skills."""
        ...

    def _build_result(self, score: int, justification: str, signals: dict | None = None) -> ParameterResult:
        """Helper to build a ParameterResult with metadata from the registry."""
        meta = PARAMETER_META[self.param_id]
        return ParameterResult(
            id=self.param_id,
            label=meta["label"],
            layer=meta["layer"],
            method=meta["method"],
            score=max(0, min(10, score)),  # clamp to 0-10
            justification=justification,
            signals=signals or {},
        )
