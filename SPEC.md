# Resume Scorer — Build Spec

**Audience:** Claude Code (implementation agent)

**Product:** A candidate-facing web app. A job seeker uploads their own resume and a target JD, and gets a score plus concrete, self-improvement-oriented feedback. Every output exists to help the candidate improve their resume — not to rank them against other candidates. Optimize justifications and `top_improvements` for actionability, in plain language a non-expert candidate understands.

**Read this whole file before writing code.** It defines a hard contract and a code-vs-LLM boundary you must respect. Do not route work through an LLM when this spec says "deterministic." When a detail is unspecified, follow the *intent* in §5 — don't silently pick a default.

**Stack:** React frontend + Python API (FastAPI). The scoring engine is a pure, standalone Python library that the API calls; it imports nothing web-related and is unit-testable with zero API calls (§5). React renders the §0 flow.

**Scope:**
- India-based roles only.
- Exactly one resume (PDF) per session. To score another resume, the user starts a New Session. No multi-resume upload.
- JD ingestion is pasted free-text only. URL ingestion is OUT of scope.
- Resume and JD are immutable once submitted in a session — no in-place editing of either. Changing input means a new session.

**Non-goals (out of scope):** multi-resume comparison or ranking, rewriting/editing the resume, in-session editing of the JD or resume, URL/JD-link ingestion, ATS integration, cover-letter scoring, non-PDF resume formats.

**Notation:** section references use §N throughout.

---

## 0. User flow (the path to build for)

The flow is strictly sequential and single-shot: one resume, one JD, one result, then New Session to start over. All processing is **in-memory only** (see §0.2).

1. **Upload resume.** PDF only. The file picker filters to `.pdf`, but acceptance requires more than the extension: on upload, the API attempts text extraction and **rejects early** if the file is not a usable text-based resume. Reject, with a clear inline message, any of:
   - non-PDF format → "PDF only."
   - password-protected / encrypted PDF → "This PDF is locked. Please upload an unlocked version."
   - scanned / image-only PDF with no recoverable text → "We couldn't read any text from this PDF. Please upload a text-based resume, not a scan."
   - corrupt / unparseable file → "We couldn't open this PDF. Please try re-saving and uploading again."
   - file exceeds the size cap (**default 10 MB**, config constant `MAX_RESUME_BYTES`) → "File too large (max 10 MB)."
   - **any other error not listed above → handle gracefully with a clear, friendly fallback message; never crash, hang, or fail silently.**

   This is the first action. Nothing else is enabled until a valid, parseable PDF is attached (sequential gating is intentional).

2. **Paste the JD.** A free-text box, enabled only after step 1 succeeds. The user pastes the JD they're scoring against. Empty input is invalid. A JD below a **soft minimum (~200 characters, config constant `JD_MIN_CHARS`)** does not block submission but surfaces a non-blocking warning ("This JD looks short — scores for JD-dependent parameters may be unreliable."), because Layer 2 scoring degrades on thin JDs. A **hard maximum (config constant `JD_MAX_CHARS`)** guards against oversized pastes that would blow LLM context.

3. **Click `Analyze Resume`** (CTA). Disabled until both a valid parseable PDF and a non-empty JD are present. On click it is **immediately disabled** for the duration of scoring to prevent double-submission.

4. **Loader** while scoring runs. Because scoring fans out across PDF parsing and multiple LLM calls, expect multi-second latency; the loader communicates that work is in progress (not a frozen screen).

5. **Results** rendered from the §1 contract: overall score /100, per-parameter scores + justifications, and the top 3 improvements. **The output must be presented in a polished, well-designed UI** — clear visual hierarchy, the overall score prominent, per-parameter scores scannable (e.g. grouped by Layer 1 / Layer 2 with visual score indicators), and the top 3 improvements highlighted as the primary call to action. This is the candidate's payoff screen; it should look and feel refined, not like a raw data dump.

6. **New Session** to score again. Resume and JD are immutable once `Analyze Resume` is clicked — no in-place editing of either input. Starting over (different resume or JD) requires a New Session, which clears all client state and discards all in-memory server state for the prior run.

### 0.1 Error handling (no silent failures)

Any failure during scoring — PDF parse error surfacing late, LLM timeout or rate-limit, or a response that fails §1 schema validation — resolves to a single **friendly error state**, not a partial or degraded result. The user sees a plain-language message ("Something went wrong while analyzing your resume. Please start a new session and try again.") and is routed to **New Session**; inputs are not preserved across the failure. There is no automatic retry of the same run and no partial-results mode.

### 0.2 Data handling (in-memory only)

Resume and JD text are processed **in memory for the duration of a single scoring run and never persisted** — not written to disk, not written to application logs, not retained after the response is returned. New Session and session expiry leave no resume or JD data behind.

There is **no cross-session cache and no durable storage of any kind**. JD skill extraction (§4) runs fresh on every analysis; within a single run its result is extracted once and reused across the Layer 2 parameters (an in-memory, within-run reuse — not persistence). No personal data ever enters durable storage anywhere in the system. Any future change to this stance (e.g. opt-in retention to improve the scorer) requires explicit user consent and is out of scope for v1.

---

## 1. Output contract (build backward from this)

Every scoring run returns exactly this JSON. Implement the schema first; everything else fills it in.

```json
{
  "overall_score": 0,                // int 0–100, = sum of the 10 parameter scores
  "parameters": [
    {
      "id": "ats_parseability",
      "label": "Structure & ATS-parseability",
      "layer": 1,                     // 1 = JD-agnostic, 2 = JD-dependent
      "method": "deterministic",      // deterministic | hybrid | llm
      "score": 0,                     // int 0–10 (this IS the param's contribution; equal weighting, sum of 10 = overall)
      "justification": "string",      // concise (≤25 words), plain language; required for every param
      "signals": {}                   // raw computed signals used (for debugging/eval)
    }
    // ... 9 more, same shape
  ],
  "top_improvements": [               // exactly 3, highest-leverage first; from the 3 lowest-scoring params (§5)
    { "param_id": "string", "title": "string", "why": "string", "fix": "string" }
  ],
  "meta": {
    "model": "string",
    "jd_source": "text",         // always "text" (paste-only; URL out of scope)
    "jd_skills_extracted_once": true,  // skills extracted once per run, reused across Layer 2 params (in-memory; no cross-session cache)
    "schema_version": "1.0"
  }
}
```

Enforce structured output on every LLM call. A run that can't produce valid JSON for this schema is a failure, not a degraded result. Note: each LLM call emits only its own `{score, justification}` fragment (or the `top_improvements` payload for that one call) — the model never produces this full §1 object; the orchestrator assembles it.

### 1.1 Invariants (the validator must enforce these)

"Exactly this JSON" is only meaningful if these always hold. Encode them in the Pydantic model so a violation is a hard failure (→ §0.1 friendly error state), never a silently-wrong result.

- **Exactly 10 parameters.** `parameters` contains precisely 10 entries — never fewer, never more. `overall_score = sum of the 10 scores` only lands in 0–100 when all 10 are present; a dropped parameter must fail validation, not quietly yield a score out of 90.
- **`id` is a closed enum, all present, no duplicates.** Every `id` must be one of the 10 known values, the set of ids must equal exactly those 10, and no id may repeat:
  `ats_parseability, length_density, section_coverage, impact_quantification, bullet_verb_quality, conciseness_clarity, keyword_match, experience_relevance, seniority_scope_fit, title_trajectory`
- **Order is non-contractual; key by `id`.** Consumers (the frontend) must look parameters up by `id`, not by array position. The engine may assemble `parameters` in any order (e.g. as parallel calls finish).

---

## 2. Parameter implementation table (the code/LLM boundary is a HARD CONSTRAINT)

For `hybrid`, the column says exactly which part is code and which is the model. **Do not move work across this line.** The deterministic spine must run and be testable with zero API calls.

### Layer 1 — JD-agnostic

| id | method | Code does | LLM does |
|---|---|---|---|
| `ats_parseability` | **deterministic** | Run the real PDF parser. Score down for: multi-column layout, content inside tables/text-boxes/images, non-standard section headings, % of text not cleanly recovered. 10 = single-column, all standard headings detected, ~100% text recovered. | nothing |
| `length_density` | **deterministic** | Infer YoE → expected page count (1 page <5yr, 2 pages senior, penalty beyond). Combine page count + words-per-page + whitespace ratio. Penalize crammed (>700 wpp) **and** sparse. | nothing |
| `section_coverage` | **deterministic** | Checklist presence: contact, summary, experience, skills, education. Partial credit for present-but-thin (e.g. experience entries missing dates). 10 = all present & complete. | nothing |
| `impact_quantification` | **hybrid** | Compute `quantified_ratio` = bullets containing number/%/₹/$/scale-word ÷ total bullets. This ratio is the spine of the score. | Judge whether metrics are *meaningful* (business outcomes) vs *vanity*. Adjust score within ±2 of the ratio-derived base. |
| `bullet_verb_quality` | **hybrid** | Check the first token of each bullet against a curated strong-verb list plus a morphological heuristic (`-ed`/`-ing` endings) → flag verb-first openers. Flag a weak-opener blocklist: "Responsible for", "Worked on", "Helped", "Tasked with", "Duties included". Compute `%` of bullets passing. That % is the base score. | Resolve only borderline bullets the rules can't classify. |
| `conciseness_clarity` | **hybrid** | Flesch readability + filler/redundancy word density = base score. | Flag near-duplicate phrasing repeated across bullets (e.g. same verb 6×). Adjust ±2. |

### Layer 2 — JD-dependent

| id | method | Code does | LLM does |
|---|---|---|---|
| `keyword_match` | **hybrid** | Match JD's normalized required/nice-to-have skill list against resume via skill taxonomy + direct text matching. Score = weighted coverage: required (heavy) vs nice-to-have (light). | **Once per run:** extract the JD's required + nice-to-have skills into a normalized list, reused across all Layer 2 params within the same run (no cross-session cache, §0.2). **Then** resolve any skills not matched directly — judge whether the resume evidences them under a different name or equivalent technology ("PyTorch" evidences "deep learning frameworks"). |
| `experience_relevance` | **hybrid** | Content-word keyword-overlap ratio between the JD and the resume's experience section → overlap prior. | Judge domain/function overlap against the §3 rubric. Overlap informs, rubric decides. |
| `seniority_scope_fit` | **hybrid** | Extract YoE + leadership signals (team size, budget, scope words). Map JD to a seniority band. | Resolve ambiguity (e.g. founder/IC hybrid). Penalize **both** under- and over-qualification. |
| `title_trajectory` | **llm** | Pass parsed title history + JD title. | Judge arc against the §3 rubric. |

---

## 3. Rubrics — embed these strings VERBATIM in the prompts

Do not paraphrase or invent your own. Each LLM-scored parameter's prompt must include its anchor block below, and must return `{score, justification}`.

**`impact_quantification` (quality adjustment):**
```
10 = Metrics tie to business outcomes (revenue, cost, scale, latency, time) with credible specifics. e.g. "Cut p95 latency 40% (1.2s→720ms) across 30K agents."
7  = Mostly quantified, but some vanity metrics or missing baselines.
4  = Few real outcomes; mostly scope-stated-without-result.
1  = Pure responsibility listing, no numbers.
```

**`bullet_verb_quality` (borderline only):**
```
Pass = bullet opens with a strong action verb and is result-first.
Fail = opens with a weak/passive phrase or states a duty, not an outcome.
```

**`conciseness_clarity` (repetition flag):**
```
10 = Tight, varied phrasing, no filler, no repeated sentence skeletons.
7  = Minor filler or one repeated verb pattern.
4  = Noticeable redundancy or padding across multiple bullets.
1  = Heavy filler, same skeleton reused throughout.
```

**`experience_relevance`:**
```
10 = Same domain AND same function as the JD.
7  = Same function in an adjacent domain, OR same domain in an adjacent function.
4  = Adjacent on both; transferable but not direct.
1  = Unrelated.
```

**`seniority_scope_fit`:**
```
10 = YoE and leadership scope sit squarely in the JD's band.
7  = Within one band; minor gap either direction.
4  = Off by ~2 bands (clearly under- or over-qualified).
1  = Severe mismatch.
```

**`title_trajectory`:**
```
10 = This role is the natural next step in the title arc.
7  = Plausible; a slight stretch up or sideways.
4  = Lateral or unclear arc; no momentum toward this role.
1  = Divergent; career points elsewhere.
```

---

## 4. Locked decisions — do NOT choose these yourself

- **Temperature = 0** on every scoring/extraction LLM call.
- **Model:** read from config/env, do not hardcode.
- **Structured output:** enforced on all LLM calls (§1).
- **JD skill extraction:** extracted **once per run** and reused across the Layer 2 parameters (in-memory only). **No cross-session cache or durable storage** (§0.2).
- **JD ingestion:** pasted free-text only. URL ingestion is out of scope (see preamble). `meta.jd_source` is always `"text"`.

---

## 5. Architecture & intent (how to fill gaps)

- Put **all** LLM calls behind a single interface (e.g. `LLMClient.score(prompt) -> {score, justification}`, with the rubric embedded in the prompt). Deterministic scorers and hybrid code-spines import nothing model-related and are unit-testable offline.
- One module per parameter, each exposing the same `score(resume, jd) -> ParameterResult` signature, so the orchestrator just maps over them and assembles §1.
- `top_improvements`: **deterministic selection** picks the 3 lowest-scoring parameters. When the 3rd and 4th are tied at the boundary, include the tied params so the eligible set may exceed 3. That eligible set — each param's `id`, score, justification, and the relevant resume excerpts — plus the JD is passed to a **single LLM call** that returns **exactly 3** improvements, highest-leverage first, and breaks any boundary tie based on the JD. Each improvement carries the `param_id` it addresses. Fixes must be concrete and pulled from the candidate's own resume — not generic advice (e.g. a low `impact_quantification` → "Add metrics to your top 5 bullets," with an example from their resume). The deterministic selection (score → sort → eligible set) is unit-testable offline; the generation/tiebreak call is mocked in tests.
- **Intent when unsure:** consistency and verifiability beat cleverness. If a choice trades a model call for a rule, take the rule. If a choice trades reproducibility for nuance, take reproducibility.

---

## 6. Build sequence (do in this order)

1. §1 schema + the orchestrator that assembles it from stub scorers.
2. The `LLMClient` interface + a mock for tests.
3. **All of Layer 1** (params 1–6), real implementations.
4. Only then: Layer 2 (params 7–10).
5. `top_improvements` last — deterministic selection of the 3 lowest params (with boundary ties) feeding a single LLM generation/tiebreak call (§5).

Ship Layer 1 as a working vertical slice before touching Layer 2.
