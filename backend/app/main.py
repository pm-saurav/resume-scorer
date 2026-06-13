"""
FastAPI application entry point.
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="Resume Scorer",
    description="Score a resume against a job description",
    version="1.0.0",
)

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def warm_parser():
    """Pre-import unstructured so the first upload doesn't pay the import cost."""
    try:
        from unstructured.partition.pdf import partition_pdf  # noqa: F401
    except Exception:
        logging.getLogger(__name__).warning(
            "unstructured unavailable; parser will use regex fallback"
        )
