"""
FastAPI routes — §0 user flow endpoints.
Resume + JD in, ScoringResult out. In-memory only (§0.2).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import JD_MAX_CHARS, JD_MIN_CHARS, MAX_RESUME_BYTES
from app.scoring.base import ResumeData
from app.scoring.llm_client import ClaudeLLMClient
from app.scoring.orchestrator import Orchestrator
from app.scoring.parameters.ats_parseability import ATSParseabilityScorer
from app.scoring.parameters.bullet_verb_quality import BulletVerbQualityScorer
from app.scoring.parameters.conciseness_clarity import ConcisenessClarityScorer
from app.scoring.parameters.experience_relevance import ExperienceRelevanceScorer
from app.scoring.parameters.impact_quantification import ImpactQuantificationScorer
from app.scoring.parameters.keyword_match import KeywordMatchScorer
from app.scoring.parameters.length_density import LengthDensityScorer
from app.scoring.parameters.section_coverage import SectionCoverageScorer
from app.scoring.parameters.seniority_scope_fit import SeniorityScopeFitScorer
from app.scoring.parameters.title_trajectory import TitleTrajectoryScorer
from app.scoring.schema import ScoringResult
from app.scoring.utils.pdf_parser import PDFParseError, validate_and_parse_pdf

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/analyze", response_model=ScoringResult)
async def analyze_resume(
    resume: UploadFile = File(...),
    jd: str = Form(...),
):
    """
    §0 flow: Upload resume PDF + paste JD → scoring result.
    All processing is in-memory; nothing persists after response.
    """

    # --- Validate JD ---
    jd_text = jd.strip()
    if not jd_text:
        raise HTTPException(status_code=422, detail="Job description cannot be empty.")

    if len(jd_text) > JD_MAX_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"Job description too long (max {JD_MAX_CHARS:,} characters).",
        )

    jd_warning = None
    if len(jd_text) < JD_MIN_CHARS:
        jd_warning = (
            "This JD looks short — scores for JD-dependent parameters may be unreliable."
        )

    # --- Validate & parse resume PDF ---
    if not resume.filename or not resume.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=422, detail="PDF only.")

    file_bytes = await resume.read()

    if len(file_bytes) > MAX_RESUME_BYTES:
        raise HTTPException(
            status_code=422,
            detail=f"File too large (max {MAX_RESUME_BYTES // (1024 * 1024)} MB).",
        )

    try:
        resume_data: ResumeData = validate_and_parse_pdf(file_bytes)
    except PDFParseError as e:
        raise HTTPException(status_code=422, detail=e.user_message)
    except Exception:
        raise HTTPException(
            status_code=422,
            detail="We couldn't open this PDF. Please try re-saving and uploading again.",
        )
    finally:
        # §0.2: discard file bytes immediately
        del file_bytes

    # --- Run scoring ---
    try:
        llm_client = ClaudeLLMClient()

        scorers = [
            ATSParseabilityScorer(),
            LengthDensityScorer(),
            SectionCoverageScorer(),
            ImpactQuantificationScorer(llm_client=llm_client),
            BulletVerbQualityScorer(llm_client=llm_client),
            ConcisenessClarityScorer(llm_client=llm_client),
            KeywordMatchScorer(llm_client=llm_client),
            ExperienceRelevanceScorer(llm_client=llm_client),
            SeniorityScopeFitScorer(llm_client=llm_client),
            TitleTrajectoryScorer(llm_client=llm_client),
        ]

        orchestrator = Orchestrator(scorers=scorers, llm_client=llm_client)
        result = await orchestrator.run(resume_data, jd_text)

        return result

    except Exception as e:
        logger.error(f"Scoring failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while analyzing your resume. Please start a new session and try again.",
        )


@router.get("/api/health")
async def health():
    return {"status": "ok"}
