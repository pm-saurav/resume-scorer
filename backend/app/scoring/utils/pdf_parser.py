"""
PDF parsing and resume data extraction.

Validation (encrypted / scanned / corrupt, §0 step 1) uses PyPDF2 + pdfplumber.
Layout signals for ats_parseability (columns, tables, text recovery) come from
pdfplumber. Semantic extraction (sections, job titles, bullets) uses
`unstructured`, which classifies elements (Title / NarrativeText / ListItem)
via layout analysis — far more reliable than flat-text regex. A regex-based
fallback remains for resilience if structured partitioning fails.
"""
from __future__ import annotations

import io
import logging
import re
from typing import Any

import pdfplumber
from PyPDF2 import PdfReader
from PyPDF2.errors import PdfReadError

from app.scoring.base import ResumeData

logger = logging.getLogger(__name__)

# --- Section heading patterns (common resume sections) ---
SECTION_PATTERNS: dict[str, re.Pattern] = {
    "contact": re.compile(
        r"(?i)^(contact\s*(info(rmation)?)?|personal\s*(info(rmation)?|details)?|address|phone|email)",
    ),
    "summary": re.compile(
        r"(?i)^(summary|objective|profile|about\s*me|professional\s*summary|career\s*summary|executive\s*summary)",
    ),
    "experience": re.compile(
        r"(?i)^(experience|work\s*experience|professional\s*experience|employment(\s*history)?|work\s*history)",
    ),
    "skills": re.compile(
        r"(?i)^(skills|technical\s*skills|core\s*competenc(ies|y)|key\s*skills|tools\s*(&|and)\s*technologies|technologies)",
    ),
    "education": re.compile(
        r"(?i)^(education|academic|qualifications|degrees?|certifications?\s*(&|and)\s*education)",
    ),
    "certifications": re.compile(
        r"(?i)^(certifications?|licenses?|accreditations?|professional\s*development)",
    ),
    "projects": re.compile(
        r"(?i)^(projects|key\s*projects|selected\s*projects|personal\s*projects)",
    ),
    "awards": re.compile(
        r"(?i)^(awards?|honors?|achievements?|recognition|publications?)",
    ),
}

# Bullet point patterns — includes (cid:NNN) artifacts from undecoded bullet glyphs
BULLET_PATTERN = re.compile(r"^[\s]*(?:[•·▪▸►◆○●\-–—\*]|\(cid:\d+\))\s*(.+)", re.MULTILINE)

# Date range like "2020 - 2024", "Jan 2021 – Present", "03/2019 - 06/2022"
DATE_RANGE_PATTERN = re.compile(
    r"(?i)((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?"
    r"(\d{1,2}[/.])?(19|20)\d{2}\s*[–—\-]|\bto\b\s*"
    r"|(present|current|till\s+date|ongoing)"
)
DATE_RANGE_STRICT = re.compile(
    r"(?i)(((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(\d{1,2}[/.])?(19|20)\d{2})"
    r"\s*(?:[–—\-]|to)\s*"
    r"(((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(\d{1,2}[/.])?(19|20)\d{2}|present|current|till\s+date|ongoing)"
)

TITLE_KEYWORDS = [
    "engineer", "developer", "manager", "director", "analyst", "designer",
    "architect", "lead", "head", "vp", "president", "consultant", "specialist",
    "coordinator", "associate", "intern", "trainee", "officer", "executive",
    "founder", "co-founder", "cto", "ceo", "cfo", "coo", "scientist",
    "researcher", "principal", "staff",
]


class PDFParseError(Exception):
    """Raised when PDF cannot be parsed — carries user-facing message."""

    def __init__(self, message: str, user_message: str):
        super().__init__(message)
        self.user_message = user_message


def validate_and_parse_pdf(file_bytes: bytes) -> ResumeData:
    """
    §0 step 1: Validate a PDF upload and extract ResumeData.
    Raises PDFParseError with user-friendly messages for all rejection cases.
    """
    # Check: encrypted / password-protected
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        if reader.is_encrypted:
            raise PDFParseError(
                "PDF is encrypted",
                "This PDF is locked. Please upload an unlocked version.",
            )
    except PdfReadError:
        raise PDFParseError(
            "Corrupt or unparseable PDF",
            "We couldn't open this PDF. Please try re-saving and uploading again.",
        )

    # Layout signals via pdfplumber (columns, tables, char counts)
    try:
        pdf = pdfplumber.open(io.BytesIO(file_bytes))
    except Exception:
        raise PDFParseError(
            "pdfplumber failed to open PDF",
            "We couldn't open this PDF. Please try re-saving and uploading again.",
        )

    pages_text: list[str] = []
    page_metadata: list[dict] = []

    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        pages_text.append(text)

        tables = page.find_tables()
        chars = page.chars or []
        has_multi_column = _detect_multi_column(chars, page.width)

        page_metadata.append({
            "page_num": i + 1,
            "table_count": len(tables),
            "has_multi_column": has_multi_column,
            "char_count": len(chars),
            "width": page.width,
            "height": page.height,
        })

    pdf.close()

    # Check: scanned / image-only (no recoverable text)
    raw_text = "\n".join(pages_text).strip()
    if len(raw_text) < 50:
        raise PDFParseError(
            "No recoverable text in PDF",
            "We couldn't read any text from this PDF. Please upload a text-based resume, not a scan.",
        )

    # Section extraction via unstructured (with regex fallback)
    sections: dict[str, str] = {}
    used_structured = False

    try:
        elements = _partition_elements(file_bytes)
        if elements:
            sections = _sections_from_elements(elements)
            used_structured = True
    except Exception as e:
        logger.warning(f"Structured partitioning failed, using regex fallback: {e}")

    if not sections:
        sections = _extract_sections_regex(raw_text)

    # Titles: date-anchored line scan on raw text — pdfplumber preserves line
    # breaks that unstructured's element merging can lose, so this is the
    # most reliable signal for "title line adjacent to a date range".
    # (Don't pass the unstructured experience section: its text is flattened.)
    titles = _extract_titles_regex(raw_text, "")

    # Bullets: bullet-char lines from raw text
    bullets = BULLET_PATTERN.findall(raw_text)

    # Infer contact info from top of resume if not found via heading
    if "contact" not in sections:
        top_text = "\n".join(raw_text.split("\n")[:10])
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", top_text) or re.search(
            r"[\+]?[\d\s\-\(\)]{10,15}", top_text
        ):
            sections["contact"] = top_text

    word_count = len(raw_text.split())

    return ResumeData(
        raw_text=raw_text,
        pages=pages_text,
        page_count=len(pages_text),
        word_count=word_count,
        bullets=bullets,
        sections=sections,
        titles=titles,
        metadata={
            "page_metadata": page_metadata,
            "has_tables": any(pm["table_count"] > 0 for pm in page_metadata),
            "has_multi_column": any(pm["has_multi_column"] for pm in page_metadata),
            "text_recovery_ratio": len(raw_text) / max(1, sum(pm["char_count"] for pm in page_metadata)),
            "structured_parser": used_structured,
        },
    )


# ---------------------------------------------------------------------------
# Structured extraction (unstructured)
# ---------------------------------------------------------------------------

def _partition_elements(file_bytes: bytes) -> list[tuple[str, str]]:
    """
    Partition the PDF into typed elements via unstructured.
    Returns [(category, text), ...] in document order.
    """
    from unstructured.partition.pdf import partition_pdf

    elements = partition_pdf(file=io.BytesIO(file_bytes), strategy="fast")
    result = []
    for el in elements:
        text = (el.text or "").strip()
        if text:
            result.append((el.category, text))
    return result


def _sections_from_elements(elements: list[tuple[str, str]]) -> dict[str, str]:
    """
    Build section_name -> content using Title elements as section boundaries.
    """
    sections: dict[str, list[str]] = {}
    current: str | None = None

    for category, text in elements:
        matched_section = None
        if category == "Title" or len(text.split()) <= 5:
            for name, pattern in SECTION_PATTERNS.items():
                if pattern.match(text):
                    matched_section = name
                    break

        if matched_section:
            current = matched_section
            sections.setdefault(current, [])
            # Keep any trailing text on the heading line ("Skills: Python, ...")
            remainder = text.split(":", 1)[1].strip() if ":" in text else ""
            if remainder:
                sections[current].append(remainder)
        elif current:
            sections[current].append(text)

    return {name: "\n".join(parts).strip() for name, parts in sections.items() if parts}




# ---------------------------------------------------------------------------
# Regex fallback extraction (kept from the original parser)
# ---------------------------------------------------------------------------

def _detect_multi_column(chars: list[dict], page_width: float) -> bool:
    """
    Heuristic: if significant text appears in both left and right halves
    of the page, it's likely multi-column.
    """
    if not chars or page_width == 0:
        return False

    midpoint = page_width / 2
    left_chars = sum(1 for c in chars if c.get("x0", 0) < midpoint * 0.45)
    right_chars = sum(1 for c in chars if c.get("x0", 0) > midpoint * 1.1)
    total = len(chars)

    if total < 20:
        return False

    return (left_chars / total > 0.2) and (right_chars / total > 0.2)


def _extract_sections_regex(text: str) -> dict[str, str]:
    """Identify resume sections by heading patterns on flat text."""
    sections: dict[str, str] = {}
    lines = text.split("\n")

    heading_positions: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        for section_name, pattern in SECTION_PATTERNS.items():
            if pattern.match(stripped):
                heading_positions.append((i, section_name))
                break

    for idx, (line_num, section_name) in enumerate(heading_positions):
        start = line_num + 1
        end = heading_positions[idx + 1][0] if idx + 1 < len(heading_positions) else len(lines)
        content = "\n".join(lines[start:end]).strip()
        sections[section_name] = content

    return sections


def _extract_titles_regex(full_text: str, experience_text: str) -> list[str]:
    """Date-anchored title extraction on flat text (fallback)."""
    titles: list[str] = []
    seen: set[str] = set()
    text = experience_text or full_text
    lines = [l.strip() for l in text.split("\n")]

    for i, line in enumerate(lines):
        if not line:
            continue
        date_match = DATE_RANGE_STRICT.search(line)
        candidates = []
        if date_match:
            inline = DATE_RANGE_STRICT.sub("", line).strip(" ,;|-–—")
            candidates.append(inline)
            candidates.extend(lines[max(0, i - 2):i])
        for cand in candidates:
            lower = cand.lower()
            if (
                cand
                and len(cand.split()) <= 10
                and any(kw in lower for kw in TITLE_KEYWORDS)
                and lower not in seen
            ):
                seen.add(lower)
                titles.append(f"{cand} ({date_match.group(0)})")
                break

    if not titles:
        # Last resort: keyword scan (original behaviour)
        for line in text.split("\n"):
            stripped = line.strip()
            lower = stripped.lower()
            if any(kw in lower for kw in TITLE_KEYWORDS) and len(stripped.split()) <= 8:
                if lower not in seen:
                    seen.add(lower)
                    titles.append(stripped)

    return titles
