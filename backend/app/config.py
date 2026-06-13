"""
Configuration constants and environment-based settings.
All config is centralized here — no magic defaults elsewhere.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env (real env vars take precedence over .env values)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# --- File upload limits ---
MAX_RESUME_BYTES: int = 10 * 1024 * 1024  # 10 MB

# --- JD limits ---
JD_MIN_CHARS: int = 200       # soft minimum; warn but don't block
JD_MAX_CHARS: int = 15_000    # hard maximum; reject

# --- LLM settings ---
LLM_MODEL: str = os.getenv("LLM_MODEL", "claude-haiku-4-5")
LLM_TEMPERATURE: float = 0.0  # locked per §4
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

# --- Schema ---
SCHEMA_VERSION: str = "1.0"

# --- Parameter IDs (closed enum, §1.1) ---
PARAMETER_IDS: list[str] = [
    "ats_parseability",
    "length_density",
    "section_coverage",
    "impact_quantification",
    "bullet_verb_quality",
    "conciseness_clarity",
    "keyword_match",
    "experience_relevance",
    "seniority_scope_fit",
    "title_trajectory",
]

LAYER_1_IDS: list[str] = PARAMETER_IDS[:6]
LAYER_2_IDS: list[str] = PARAMETER_IDS[6:]
