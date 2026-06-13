# Resume Scorer

A candidate-facing web app that scores a resume against a target job description (JD) and returns concrete, self-improvement-oriented feedback. A job seeker uploads their resume (PDF) and pastes a JD, and gets back an overall score out of 100, a breakdown across 10 parameters with plain-language justifications, and the top 3 highest-leverage improvements pulled from their own resume.

Every output is designed to help the candidate improve — not to rank them against other people.

## Features

- **Single-shot flow:** one resume + one JD → one result, then start a New Session to score again.
- **10-parameter score (0–100):** equal-weighted, split across two layers.
  - *Layer 1 (JD-agnostic):* structure & ATS-parseability, length & density, section coverage, impact quantification, bullet/verb quality, conciseness & clarity.
  - *Layer 2 (JD-dependent):* keyword match, experience relevance, seniority/scope fit, title trajectory.
- **Deterministic where it counts:** structural and rule-based parameters run as pure Python with zero LLM calls, so scores are reproducible and unit-testable offline. The LLM is used only for judgment calls (meaningful vs. vanity metrics, domain relevance, etc.).
- **Top 3 improvements:** the 3 lowest-scoring parameters feed a single LLM call that returns concrete fixes with examples taken from the candidate's own resume.
- **Privacy by design:** resume and JD text are processed in memory only — never written to disk, logs, or any database, and discarded after the response.
- **Graceful errors:** locked PDFs, scanned/image-only PDFs, oversized files, and parse failures all surface clear inline messages instead of crashing.

## Tech Stack

- **Frontend:** React 19 + Vite + Tailwind CSS
- **Backend:** Python (FastAPI), pdfplumber / PyPDF2 / unstructured for PDF parsing
- **LLM:** Anthropic Claude (model configurable via env; defaults to `claude-haiku-4-5`)

## Architecture

The scoring engine is a standalone Python library that imports nothing web-related, so it can be tested with zero API calls. The FastAPI layer just calls into it and the React app renders the result.

```
Resume Scorer/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI entry point
│   │   ├── config.py            # central config + env settings
│   │   ├── api/routes.py        # HTTP endpoints
│   │   └── scoring/             # pure scoring engine (no web deps)
│   │       ├── orchestrator.py  # fans out scorers, assembles output
│   │       ├── llm_client.py    # single LLM interface (mockable)
│   │       ├── schema.py        # Pydantic output contract + invariants
│   │       ├── parameters/      # one module per scored parameter
│   │       └── utils/           # pdf_parser, skill_taxonomy
│   ├── tests/                   # offline unit tests (no API calls)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/          # FileUpload, ScoreRing, ResultsView, ...
│   └── package.json
├── SPEC.md                      # full build specification
└── run.sh                       # start backend + frontend together
```

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- An Anthropic API key

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env          # then add your key to backend/.env
```

Add your key to `backend/.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Run it:

```bash
uvicorn app.main:app --reload --port 8000
```

API docs are then available at `http://localhost:8000/docs`.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173`.

### Run both at once

From the project root, with your key set in `backend/.env`:

```bash
./run.sh
```

## Testing

The scoring engine's deterministic logic is unit-tested without any API calls:

```bash
cd backend
source venv/bin/activate
pytest
```

## How Scoring Works

1. The uploaded PDF is parsed and validated (rejected early if locked, scanned, corrupt, or oversized).
2. Layer 1 parameters score the resume on its own merits.
3. The JD's required and nice-to-have skills are extracted once, then reused across all Layer 2 parameters for that run.
4. Each parameter returns a score (0–10) and a one-to-two-sentence justification.
5. The 10 scores sum to the overall score (0–100); the 3 lowest-scoring parameters generate the top 3 improvements.

See [`SPEC.md`](SPEC.md) for the full contract, the code-vs-LLM boundary, and scoring rubrics.

## Scope

- India-based roles, one resume (PDF) per session, JD pasted as free text.
- Out of scope: multi-resume comparison, resume rewriting, URL/JD-link ingestion, ATS integration, cover-letter scoring, non-PDF formats.
