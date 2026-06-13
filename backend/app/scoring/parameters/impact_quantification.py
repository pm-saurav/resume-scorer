"""
impact_quantification — Layer 1, HYBRID.
Code: Compute quantified_ratio = bullets with numbers/metrics ÷ total bullets.
LLM: Judge whether metrics are meaningful (business outcomes) vs vanity. Adjust ±2.
"""
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

# Patterns that indicate quantification
METRIC_PATTERNS = [
    re.compile(r"\d+%"),                          # percentages
    re.compile(r"[₹$€£]\s*[\d,.]+"),              # currency
    re.compile(r"[\d,.]+\s*[₹$€£]"),              # currency (suffix)
    re.compile(r"\b\d{2,}\b"),                     # numbers >= 10
    re.compile(r"\b\d+[xX]\b"),                    # multipliers like 3x, 10X
    re.compile(r"(?i)\b(million|billion|thousand|lakh|crore|mn|bn|cr|lac)\b"),  # scale words
    re.compile(r"(?i)\b\d+\s*(users?|clients?|customers?|employees?|team members?)\b"),
]

RUBRIC = """10 = Metrics tie to business outcomes (revenue, cost, scale, latency, time) with credible specifics. e.g. "Cut p95 latency 40% (1.2s→720ms) across 30K agents."
7  = Mostly quantified, but some vanity metrics or missing baselines.
4  = Few real outcomes; mostly scope-stated-without-result.
1  = Pure responsibility listing, no numbers."""


class ImpactQuantificationScorer(BaseScorer):
    param_id = ParameterId.IMPACT_QUANTIFICATION

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}
        bullets = resume.bullets

        if not bullets:
            return self._build_result(
                1,
                "No bullet points found in resume to evaluate for impact metrics.",
                {"total_bullets": 0, "quantified_bullets": 0, "quantified_ratio": 0},
            )

        # Deterministic spine: compute quantified_ratio
        quantified = []
        for bullet in bullets:
            is_quantified = any(p.search(bullet) for p in METRIC_PATTERNS)
            quantified.append(is_quantified)

        quantified_count = sum(quantified)
        total = len(bullets)
        ratio = quantified_count / total

        signals["total_bullets"] = total
        signals["quantified_bullets"] = quantified_count
        signals["quantified_ratio"] = round(ratio, 3)

        # Base score from ratio (0–10 scale)
        base_score = round(ratio * 10)
        base_score = max(1, min(10, base_score))
        signals["base_score"] = base_score

        # LLM adjustment: judge quality of metrics (±2)
        if self.llm_client:
            try:
                sample_bullets = bullets[:20]  # cap for context
                bullet_text = "\n".join(f"- {b}" for b in sample_bullets)

                prompt = (
                    f"You are scoring a resume's impact quantification quality.\n\n"
                    f"RUBRIC:\n{RUBRIC}\n\n"
                    f"The deterministic analysis found {quantified_count}/{total} bullets "
                    f"contain metrics (ratio: {ratio:.1%}), giving a base score of {base_score}/10.\n\n"
                    f"RESUME BULLETS:\n{bullet_text}\n\n"
                    f"Judge whether the metrics are meaningful business outcomes or vanity metrics. "
                    f"Return a score adjustment between -2 and +2 (integer) and justification.\n"
                    f"Return JSON: {{\"score\": <int 0-10>, \"justification\": \"<string>\"}}\n"
                    f"The final score should be base_score ({base_score}) + your adjustment, clamped to 0-10."
                )

                llm_result = self.llm_client.score(prompt)
                llm_score = llm_result["score"]
                # Enforce ±2 constraint
                adjusted = max(base_score - 2, min(base_score + 2, llm_score))
                adjusted = max(0, min(10, adjusted))

                signals["llm_adjustment"] = adjusted - base_score
                signals["llm_raw_score"] = llm_score

                return self._build_result(
                    adjusted,
                    llm_result["justification"],
                    signals,
                )
            except Exception:
                # Fall back to deterministic score
                pass

        # Deterministic-only fallback
        justification = (
            f"{quantified_count} of {total} bullets ({ratio:.0%}) contain quantified metrics. "
            f"{'Good use of numbers to demonstrate impact.' if ratio > 0.5 else 'More metrics would strengthen impact claims.'}"
        )
        return self._build_result(base_score, justification, signals)
