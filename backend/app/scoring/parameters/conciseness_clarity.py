"""
conciseness_clarity — Layer 1, HYBRID.
Code: Flesch readability + filler/redundancy word density = base score.
LLM: Flag near-duplicate phrasing repeated across bullets. Adjust ±2.
"""
import re

from app.scoring.base import BaseScorer, ResumeData
from app.scoring.schema import ParameterId, ParameterResult

# Filler / redundancy words and phrases
FILLER_WORDS = [
    "very", "really", "basically", "actually", "just", "quite",
    "somewhat", "rather", "fairly", "pretty much", "kind of",
    "sort of", "in order to", "due to the fact that",
    "for the purpose of", "with regard to", "in terms of",
    "at the end of the day", "going forward", "leverage",
    "utilize", "synergy", "paradigm", "proactive", "robust",
    "innovative", "cutting-edge", "state-of-the-art",
    "etc", "and so on", "and so forth", "various", "numerous",
    "successfully",  # often filler in resumes
]

RUBRIC = """10 = Tight, varied phrasing, no filler, no repeated sentence skeletons.
7  = Minor filler or one repeated verb pattern.
4  = Noticeable redundancy or padding across multiple bullets.
1  = Heavy filler, same skeleton reused throughout."""


class ConcisenessClarityScorer(BaseScorer):
    param_id = ParameterId.CONCISENESS_CLARITY

    def score(self, resume: ResumeData, jd: str, **kwargs) -> ParameterResult:
        signals: dict = {}
        text = resume.raw_text

        # 1. Flesch Reading Ease
        flesch = self._compute_flesch(text)
        signals["flesch_reading_ease"] = round(flesch, 1)

        # 2. Filler word density
        word_count = len(text.split())
        filler_count = 0
        filler_found = []
        lower_text = text.lower()
        for filler in FILLER_WORDS:
            count = lower_text.count(filler)
            if count > 0:
                filler_count += count
                filler_found.append(f"{filler} ({count})")

        filler_density = filler_count / max(1, word_count)
        signals["filler_count"] = filler_count
        signals["filler_density"] = round(filler_density, 4)
        signals["filler_examples"] = filler_found[:5]

        # 3. Average bullet length (overly long bullets = not concise)
        bullets = resume.bullets
        avg_bullet_words = 0
        if bullets:
            avg_bullet_words = sum(len(b.split()) for b in bullets) / len(bullets)
        signals["avg_bullet_words"] = round(avg_bullet_words, 1)

        # Base score computation
        base_score = 10.0

        # Flesch penalty (resumes should be readable: 30-60 is good, <30 = dense)
        if flesch < 20:
            base_score -= 2.0
        elif flesch < 30:
            base_score -= 1.0
        # Very high Flesch (>70) is fine for resumes

        # Filler density penalty
        if filler_density > 0.03:
            base_score -= 3.0
        elif filler_density > 0.02:
            base_score -= 2.0
        elif filler_density > 0.01:
            base_score -= 1.0

        # Bullet length penalty
        if avg_bullet_words > 30:
            base_score -= 1.5
        elif avg_bullet_words > 25:
            base_score -= 0.5

        base_score = max(1, min(10, round(base_score)))
        signals["base_score"] = base_score

        # LLM: check for repeated phrasing patterns (±2)
        if self.llm_client and bullets:
            try:
                sample = bullets[:20]
                bullet_text = "\n".join(f"- {b}" for b in sample)

                prompt = (
                    f"You are evaluating resume bullet conciseness and variety.\n\n"
                    f"RUBRIC:\n{RUBRIC}\n\n"
                    f"The deterministic analysis gives a base score of {base_score}/10 "
                    f"(Flesch readability: {flesch:.0f}, filler density: {filler_density:.1%}, "
                    f"avg bullet length: {avg_bullet_words:.0f} words).\n\n"
                    f"RESUME BULLETS:\n{bullet_text}\n\n"
                    f"Check for near-duplicate phrasing or repeated sentence structures across bullets. "
                    f"Return a final score (base ± up to 2) and justification.\n"
                    f"Return JSON: {{\"score\": <int 0-10>, \"justification\": \"<string>\"}}"
                )

                llm_result = self.llm_client.score(prompt)
                llm_score = llm_result["score"]
                adjusted = max(base_score - 2, min(base_score + 2, llm_score))
                adjusted = max(0, min(10, adjusted))

                signals["llm_adjustment"] = adjusted - base_score

                return self._build_result(adjusted, llm_result["justification"], signals)
            except Exception:
                pass

        # Deterministic fallback
        parts = []
        if filler_count > 0:
            parts.append(f"{filler_count} filler words/phrases detected")
        if avg_bullet_words > 25:
            parts.append(f"bullets average {avg_bullet_words:.0f} words (consider trimming)")
        if flesch < 30:
            parts.append("dense readability; consider simpler phrasing")

        if parts:
            justification = f"{'; '.join(parts)}.".capitalize()
        else:
            justification = "Writing is concise with good variety and minimal filler. Clear, scannable bullets."

        return self._build_result(base_score, justification, signals)

    @staticmethod
    def _compute_flesch(text: str) -> float:
        """Compute Flesch Reading Ease score."""
        sentences = re.split(r"[.!?]+", text)
        sentences = [s.strip() for s in sentences if s.strip()]
        words = text.split()
        syllable_count = sum(ConcisenessClarityScorer._count_syllables(w) for w in words)

        num_sentences = max(1, len(sentences))
        num_words = max(1, len(words))
        num_syllables = max(1, syllable_count)

        flesch = (
            206.835
            - 1.015 * (num_words / num_sentences)
            - 84.6 * (num_syllables / num_words)
        )
        return flesch

    @staticmethod
    def _count_syllables(word: str) -> int:
        """Rough syllable count heuristic."""
        word = word.lower().strip(".,;:!?\"'()-")
        if not word:
            return 0
        count = 0
        vowels = "aeiouy"
        prev_vowel = False
        for char in word:
            is_vowel = char in vowels
            if is_vowel and not prev_vowel:
                count += 1
            prev_vowel = is_vowel
        # Adjust for silent 'e'
        if word.endswith("e") and count > 1:
            count -= 1
        return max(1, count)
