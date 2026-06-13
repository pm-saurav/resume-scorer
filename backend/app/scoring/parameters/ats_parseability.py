"""
ats_parseability — Layer 1, DETERMINISTIC.
Score down for: multi-column layout, content inside tables/text-boxes/images,
non-standard section headings, % of text not cleanly recovered.
10 = single-column, all standard headings detected, ~100% text recovered.
"""
from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult
from app.scoring.utils.pdf_parser import SECTION_PATTERNS


class ATSParseabilityScorer(BaseScorer):
    param_id = ParameterId.ATS_PARSEABILITY

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}
        penalties = 0.0

        # 1. Multi-column detection (major ATS issue)
        has_multi_column = resume.metadata.get("has_multi_column", False)
        signals["has_multi_column"] = has_multi_column
        if has_multi_column:
            penalties += 3.0

        # 2. Tables detected (ATS often can't parse tables)
        has_tables = resume.metadata.get("has_tables", False)
        signals["has_tables"] = has_tables
        if has_tables:
            penalties += 2.0

        # 3. Standard section headings detected
        standard_sections = ["contact", "summary", "experience", "skills", "education"]
        detected = [s for s in standard_sections if s in resume.sections]
        section_ratio = len(detected) / len(standard_sections)
        signals["standard_sections_detected"] = detected
        signals["section_detection_ratio"] = section_ratio
        # Penalize missing standard headings
        penalties += (1 - section_ratio) * 2.0

        # 4. Text recovery ratio
        recovery = resume.metadata.get("text_recovery_ratio", 1.0)
        signals["text_recovery_ratio"] = recovery
        if recovery < 0.8:
            penalties += 2.0
        elif recovery < 0.95:
            penalties += 1.0

        # 5. Very low character count per page (might be image-heavy)
        page_metadata = resume.metadata.get("page_metadata", [])
        avg_chars = (
            sum(pm.get("char_count", 0) for pm in page_metadata) / max(1, len(page_metadata))
        )
        signals["avg_chars_per_page"] = avg_chars
        if avg_chars < 200:
            penalties += 1.5

        # Compute final score
        raw_score = max(0, 10 - penalties)
        score = round(raw_score)
        score = max(0, min(10, score))

        # Build justification
        issues = []
        if has_multi_column:
            issues.append("a multi-column layout may confuse ATS parsers")
        if has_tables:
            issues.append("tables may not be read correctly by ATS software")
        missing = [s for s in standard_sections if s not in resume.sections]
        if missing:
            issues.append(f"add standard headings for: {', '.join(missing)}")
        if recovery < 0.95:
            issues.append(f"only {recovery:.0%} of text could be cleanly extracted")

        if issues:
            justification = f"{'; '.join(issues)}.".capitalize()
        else:
            justification = (
                "Clean single-column layout with standard headings — "
                "ATS software can read this resume reliably."
            )

        return self._build_result(score, justification, signals)
