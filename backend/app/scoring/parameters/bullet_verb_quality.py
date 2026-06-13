"""
bullet_verb_quality — Layer 1, HYBRID.
Code: POS-tag first token of each bullet → flag verb-first openers.
Flag weak-opener blocklist. Compute % passing. That % is the base score.
LLM: Resolve only borderline bullets the rules can't classify.
"""
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

# Weak opener blocklist (case-insensitive prefix match)
WEAK_OPENERS = [
    "responsible for",
    "worked on",
    "helped",
    "tasked with",
    "duties included",
    "duties include",
    "involved in",
    "participated in",
    "was responsible",
    "assisted with",
    "assisted in",
    "handled",
    "was involved",
    "was tasked",
    "took part in",
]

# Strong action verbs (common resume power verbs)
STRONG_VERBS = {
    "achieved", "accelerated", "administered", "advanced", "analyzed", "architected",
    "automated", "boosted", "built", "championed", "co-led", "consolidated",
    "created", "decreased", "delivered", "deployed", "designed", "developed",
    "directed", "drove", "earned", "enabled", "engineered", "established",
    "exceeded", "executed", "expanded", "facilitated", "founded", "generated",
    "grew", "guided", "headed", "implemented", "improved", "increased",
    "influenced", "initiated", "innovated", "integrated", "introduced",
    "launched", "led", "managed", "mentored", "migrated", "modernized",
    "negotiated", "optimized", "orchestrated", "organized", "oversaw",
    "partnered", "pioneered", "planned", "presented", "produced", "programmed",
    "proposed", "published", "raised", "rebuilt", "reduced", "refactored",
    "reengineered", "resolved", "restructured", "revamped", "scaled",
    "secured", "simplified", "spearheaded", "standardized", "streamlined",
    "strengthened", "supervised", "surpassed", "transformed", "translated",
    "tripled", "unified", "upgraded", "utilized",
}

RUBRIC = """Pass = bullet opens with a strong action verb and is result-first.
Fail = opens with a weak/passive phrase or states a duty, not an outcome."""


class BulletVerbQualityScorer(BaseScorer):
    param_id = ParameterId.BULLET_VERB_QUALITY

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}
        bullets = resume.bullets

        if not bullets:
            return self._build_result(
                1,
                "No bullet points found in the resume.",
                {"total_bullets": 0},
            )

        strong_count = 0
        weak_count = 0
        borderline_bullets = []

        for bullet in bullets:
            stripped = bullet.strip()
            if not stripped:
                continue

            classification = self._classify_bullet(stripped)
            if classification == "strong":
                strong_count += 1
            elif classification == "weak":
                weak_count += 1
            else:
                borderline_bullets.append(stripped)

        total = strong_count + weak_count + len(borderline_bullets)
        if total == 0:
            return self._build_result(1, "No classifiable bullet points found.", {})

        signals["strong_count"] = strong_count
        signals["weak_count"] = weak_count
        signals["borderline_count"] = len(borderline_bullets)
        signals["total_classified"] = total

        # LLM resolves borderlines
        resolved_strong = 0
        if borderline_bullets and self.llm_client:
            try:
                sample = borderline_bullets[:15]
                bullet_text = "\n".join(f"{i+1}. {b}" for i, b in enumerate(sample))

                prompt = (
                    f"You are classifying resume bullet points.\n\n"
                    f"RUBRIC:\n{RUBRIC}\n\n"
                    f"For each bullet below, classify as 'pass' or 'fail'.\n"
                    f"Return JSON: {{\"results\": [\"pass\" or \"fail\", ...]}}\n\n"
                    f"BULLETS:\n{bullet_text}"
                )

                schema = {
                    "type": "object",
                    "properties": {
                        "results": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["pass", "fail"]},
                        }
                    },
                    "required": ["results"],
                    "additionalProperties": False,
                }
                result = self.llm_client.generate(prompt, schema=schema)
                results = result.get("results", [])
                resolved_strong = sum(1 for r in results if r.lower() == "pass")
                signals["llm_resolved_pass"] = resolved_strong
                signals["llm_resolved_fail"] = len(results) - resolved_strong
            except Exception:
                # Treat borderlines as 50/50
                resolved_strong = len(borderline_bullets) // 2
        else:
            resolved_strong = len(borderline_bullets) // 2

        passing = strong_count + resolved_strong
        ratio = passing / total
        score_val = max(1, min(10, round(ratio * 10)))

        signals["pass_ratio"] = round(ratio, 3)

        weak_examples = []
        for bullet in bullets[:20]:
            stripped = bullet.strip()
            if self._classify_bullet(stripped) == "weak":
                weak_examples.append(stripped[:80])
                if len(weak_examples) >= 3:
                    break

        # Tone follows the score band so text never contradicts the number
        base = f"{passing}/{total} bullets ({ratio:.0%}) open with strong action verbs."
        if score_val >= 8:
            tone = " Strong, result-first phrasing throughout."
        elif score_val >= 5:
            tone = " Rewrite the weaker openers to start with an action verb."
        else:
            tone = " Most bullets need stronger, result-first openers."
        if weak_examples and score_val < 8:
            tone += f' E.g.: "{weak_examples[0]}".'

        return self._build_result(score_val, base + tone, signals)

    @staticmethod
    def _classify_bullet(text: str) -> str:
        """Classify a bullet as 'strong', 'weak', or 'borderline'."""
        lower = text.lower().strip()

        # Check weak openers
        for weak in WEAK_OPENERS:
            if lower.startswith(weak):
                return "weak"

        # Check if first word is a strong verb
        first_word = re.split(r"[\s,;:]", lower)[0] if lower else ""
        # Remove common leading characters
        first_word = first_word.strip("•·▪▸►◆○●-–—*").strip()

        if first_word in STRONG_VERBS:
            return "strong"

        # Check if first word looks like a verb (past tense -ed or -ing ending)
        if first_word.endswith(("ed", "ing")) and len(first_word) > 4:
            return "strong"

        return "borderline"
