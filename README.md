# Orbitarium

An interactive 3D space and astronomy retrieval-augmented generation (RAG) librarian grounded in a curated Wikipedia corpus with inline citations and strict refusal gates.

## Live demo

Try the hosted demo: [https://codefredrik.github.io/Orbitarium/](https://codefredrik.github.io/Orbitarium/)

The hosted GitHub Pages build runs in demo-only mode and replays recorded answers; live mode requires running the Python backend.

## What it is

Orbitarium answers questions about astronomy, astrophysics, cosmology, planetary science, and spaceflight history using only passages verified from a 326-article (3,479-chunk) Wikipedia snapshot. Every answer cites retrieved sources inline (`[1]`, `[2]`), plots all 3,479 chunks in an interactive 3D Three.js UMAP embedding starfield with live camera framing and source cards, splits cited passages from uncited retrieved context, and refuses off-topic or ungrounded questions instead of inventing facts.

## Architecture

```mermaid
flowchart TD
    Q["User question"] --> RW["Follow-up query rewrite (Gemini / pass-through offline)"]
    RW --> HR["Hybrid retrieval (BGE dense FAISS + BM25, RRF merge)"]
    HR --> CE["Cross-encoder rerank (BAAI/bge-reranker-base, max 2 chunks/article)"]
    CE --> RG["Relevance gate (threshold 0.15) + Designator entity check"]
    RG -- "Refuse (off-topic / ungrounded / missing entity)" --> REF["Grounded refusal response"]
    RG -- "Pass with GEMINI_API_KEY" --> GEM["Gemini Flash streaming answer with [n] citations"]
    RG -- "Pass without key / Gemini fallback" --> OFF["Offline extractive excerpts fallback"]
    REF --> SSE["FastAPI SSE stream"]
    GEM --> SSE
    OFF --> SSE
    SSE --> UI["3D UI (Three.js embedding starfield + cited sources + cards)"]
```

## What Gemini does and does not do

- **What Gemini does:** rewrites multi-turn follow-up questions into standalone search queries and streams the cited natural-language answer from the selected context passages.
- **What runs locally without a key:** BGE query/passage embedding, FAISS dense search, BM25 sparse search, Reciprocal Rank Fusion (RRF), cross-encoder reranking, the relevance threshold gate, designator entity checking, rate limiting, and the extractive offline fallback all run locally on CPU with no API key required.

## Evaluation

Source: `eval/results/latest.md` (`split: all`, `60` cases, of which `49` are answer cases and `11` are refusal cases). Note that the benchmark cases were written by a model; the holdout split was run once, after which corpus fixes were applied and the designator entity check was developed after inspecting dev failures, so these metrics represent pooled evaluation rather than a clean held-out estimate.

### Retrieval ablation (49 answer cases)

| Configuration | hit@1 | hit@3 | hit@5 | MRR |
| --- | ---: | ---: | ---: | ---: |
| Dense only (BGE FAISS) | 0.796 | 0.959 | 0.980 | 0.874 |
| BM25 only | 0.592 | 0.816 | 0.878 | 0.723 |
| Hybrid RRF | 0.735 | 0.959 | 0.980 | 0.841 |
| Hybrid + cross-encoder rerank | 0.898 | 0.959 | 0.980 | 0.927 |

### Refusal gates and 3D map purity

- **Off-topic refusals:** `5/5`
- **Invented-entity refusals:** `1/6` with the relevance gate alone, improving to `6/6` with the designator entity check
- **False refusals on real questions:** `0/49`
- **Cross-article category purity (3D map):** `0.862`

### Generation checks (earlier index build, 35 cases)

- **Valid citation formatting:** `26` of `27` answered cases
- **Cited the expected article:** `25` of `27` answered cases
- **Refusals respected:** `8` of `8` refusal cases refused
- **No greeting openers:** `35` of `35` cases

To reproduce the retrieval and gate benchmark locally on the dev split:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev
```

## Design decisions

- **Config-driven domains:** personas, facets, starter prompts, off-topic keywords, and taxonomies live in `config/domain.orbitarium.yaml` (and `config/domain.history.yaml`), selected via `DOMAIN_FILE` and `DATA_DIR` rather than hardcoded logic.
- **Per-article chunk cap:** reranking caps results at 2 chunks per Wikipedia article so multi-part answers draw evidence across distinct articles instead of exhausting the 4-chunk context budget on one page.
- **Designator entity check (`app/rag/guard.py`):** catches fabricated mission or object designators (such as `Luna 47` or `Kepler-99c`) whose surrounding terms score high in dense/reranker retrieval, verifying exact designator presence against the retrieved text.
- **Demo mode:** static builds (`VITE_DEMO_ONLY=1`) bundle recorded real pipeline SSE sessions in `frontend/public/demo/`, skip backend health checks unless overridden with `?api=`, and preserve UI exploration, citation highlighting, and refusal behavior with zero server cost.
- **Why the backend is not on free hosting:** running `BAAI/bge-base-en-v1.5`, `BAAI/bge-reranker-base`, and the FAISS/BM25 indexes in memory exceeds typical free-tier RAM and cold-start limits, while GitHub Pages hosts only static assets.

## Limitations

- Built from a Wikipedia-only snapshot of `326` articles (`3,479` chunks), not a general web index.
- Evaluation uses a small, model-written benchmark rather than a large independent human-annotated test set.
- No automated claim-level faithfulness check runs on generated prose; generation checks only verify that bracket citations exist and point at the expected article.
- Answers can occasionally over-generalize across multiple retrieved sources.
- Capping context at `2` chunks per article keeps multi-source coverage broad but makes single-article answers relatively brief.
- Some curated seed titles resolve via redirects to broader Wikipedia articles.
- The public hosted GitHub Pages deployment is strictly demo-only (replaying pre-recorded sessions).
- Free-tier cloud hosting cannot comfortably run the local embedding and cross-encoder reranking models in memory.

## Quickstart

Clone the repository and pull Git LFS artifacts (the search indexes in `data/orbitarium/`):

```powershell
git lfs pull
python -m venv .venv
pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY
```

Start the FastAPI backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 7860
```

Build the Vite frontend (served by FastAPI at `/`):

```powershell
cd frontend
npm install
npm run build
```

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/
cd frontend
npm test
```

Run the development evaluation split:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev
```

## Live mode for a demo

To point the hosted demo UI at your local FastAPI backend over HTTPS without deploying models to the cloud, start the backend locally, start a Cloudflare quick tunnel, and pass the tunnel URL in `?api=`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 7860
cloudflared tunnel --url http://127.0.0.1:7860
```

Then open:

```text
https://codefredrik.github.io/Orbitarium/?api=https://<random>.trycloudflare.com
```

Note: for live demo tunneling, only `*.trycloudflare.com` quick-tunnel URLs are accepted, and `CORS_ORIGINS` includes `https://codefredrik.github.io`.

## Repository layout

- `app/` - FastAPI server, domain loader, hybrid FAISS+BM25 retriever, cross-encoder reranker, guardrails, and Gemini streaming client
- `config/` - Domain configs (`domain.orbitarium.yaml`, `domain.history.yaml`) and curated seed topic lists
- `data/orbitarium/` - Prebuilt Orbitarium FAISS index, BM25 index, chunk metadata, ingestion report, and 3D map coordinates
- `docs/` - Frontend and system design specification (`DESIGN.md`)
- `eval/` - Benchmark test cases (`cases.yaml`) and evaluation summary (`results/latest.md`)
- `frontend/` - Vanilla JS + Three.js 3D starfield UI, citation overlay, source cards, Vite build configs, and Node unit tests
- `scripts/` - Corpus ingestion, UMAP projection, fixture/demo recording, evaluation, and Playwright screenshot verification
- `static/` - Fallback placeholder HTML served when `frontend/dist` has not been built
- `tests/` - Backend, retrieval, guard, domain, demo-data, and frontend-dist test suite (`pytest`)
- `.github/` - GitHub Actions workflow (`workflows/pages.yml`) for building and deploying demo assets to GitHub Pages

Root files: `README.md`, `AGENTS.md`, `requirements.txt`, `requirements-dev.txt`, `Dockerfile`, `.env.example`, `.gitignore`, `.gitattributes`, `.dockerignore` (plus `pytest.ini` for test runner config).

## Data and licenses

- Corpus passages are derived from Wikipedia articles licensed under CC BY-SA 4.0.
- Source card thumbnails load from Wikimedia Commons; see each linked article or Commons file page for its individual image license.

Copyright (c) 2026 Fredrik. All rights reserved. Text derived from Wikipedia is CC BY-SA 4.0; images come from Wikimedia Commons under their own licenses.
