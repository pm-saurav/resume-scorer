"""Tests for §1 contract schema invariants."""
import pytest
from app.scoring.schema import (
    Improvement,
    ParameterId,
    ParameterResult,
    ScoringMeta,
    ScoringResult,
    ScoringMethod,
    PARAMETER_META,
)


def _make_param(pid: ParameterId, score: int = 5) -> ParameterResult:
    meta = PARAMETER_META[pid]
    return ParameterResult(
        id=pid,
        label=meta["label"],
        layer=meta["layer"],
        method=meta["method"],
        score=score,
        justification="Test justification.",
        signals={},
    )


def _make_improvements() -> list[Improvement]:
    return [
        Improvement(param_id="ats_parseability", title="T1", why="W1", fix="F1"),
        Improvement(param_id="length_density", title="T2", why="W2", fix="F2"),
        Improvement(param_id="section_coverage", title="T3", why="W3", fix="F3"),
    ]


def _make_meta() -> ScoringMeta:
    return ScoringMeta(model="test-model", schema_version="1.0")


def test_valid_result():
    params = [_make_param(pid, score=5) for pid in ParameterId]
    result = ScoringResult(
        overall_score=50,
        parameters=params,
        top_improvements=_make_improvements(),
        meta=_make_meta(),
    )
    assert result.overall_score == 50
    assert len(result.parameters) == 10


def test_wrong_overall_score_fails():
    params = [_make_param(pid, score=5) for pid in ParameterId]
    with pytest.raises(ValueError, match="overall_score"):
        ScoringResult(
            overall_score=99,  # wrong sum
            parameters=params,
            top_improvements=_make_improvements(),
            meta=_make_meta(),
        )


def test_missing_parameter_fails():
    params = [_make_param(pid) for pid in list(ParameterId)[:9]]  # only 9
    with pytest.raises(ValueError, match="10 parameters"):
        ScoringResult(
            overall_score=45,
            parameters=params,
            top_improvements=_make_improvements(),
            meta=_make_meta(),
        )


def test_duplicate_parameter_fails():
    params = [_make_param(pid) for pid in ParameterId]
    params[0] = _make_param(ParameterId.LENGTH_DENSITY)  # duplicate
    with pytest.raises(ValueError):
        ScoringResult(
            overall_score=50,
            parameters=params,
            top_improvements=_make_improvements(),
            meta=_make_meta(),
        )


def test_score_out_of_range():
    with pytest.raises(ValueError):
        ParameterResult(
            id=ParameterId.ATS_PARSEABILITY,
            label="Test",
            layer=1,
            method=ScoringMethod.DETERMINISTIC,
            score=11,  # >10
            justification="Test",
        )


def test_improvements_must_be_exactly_3():
    params = [_make_param(pid) for pid in ParameterId]
    with pytest.raises(ValueError):
        ScoringResult(
            overall_score=50,
            parameters=params,
            top_improvements=_make_improvements()[:2],  # only 2
            meta=_make_meta(),
        )
