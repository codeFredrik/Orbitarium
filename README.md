# Orbitarium

Orbitarium is a retrieval-augmented generation (RAG) librarian for astronomy, astrophysics, cosmology, planetary science, and the history of space exploration. It answers questions only from retrieved source passages, returning inline bracket citations that point back to the underlying chunks, and it refuses questions that the corpus cannot support. The knowledge base is built from public mission and reference sources, and the whole stack runs locally on CPU.

**Status:** the 3D interactive frontend is in progress. The `frontend/` Vite workspace currently contains the design tokens and a landing scaffold; the current served UI is a placeholder page that points at the API.

## Architecture

- **Hybrid retrieval** — dense FAISS search and sparse BM25 search are merged with Reciprocal Rank Fusion (RRF), then filtered by domain facets and optional year ranges.
- **Cross-encoder reranking** — a BGE reranker rescores the merged candidates before any of them reach the prompt.
- **Relevance gate and entity check** — queries whose best reranked score falls below the threshold are refused as ungrounded, and mission/object designators absent from the retrieved context are rejected instead of invented.
- **Gemini streaming with offline fallback** — answers stream token by token from Gemini over its OpenAI-compatible endpoint, and a local extractive fallback keeps the app usable without an API key.
- **Config-driven domains** — personas, facets, starter questions, off-topic patterns, and facet taxonomies live in `config/domain.*.yaml`, so the engine can be re-themed without code changes.

## Quickstart

```powershell
git lfs pull
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
Copy-Item .env.example .env   # then set GEMINI_API_KEY
uvicorn app.main:app --host 127.0.0.1 --port 7860
```

Run the test suite:

```powershell
.\.venv\Scripts\pytest.exe -q tests/
```

Run the development evaluation split:

```powershell
python scripts/evaluate.py --split dev
```

Evaluation numbers will be added once the benchmark is finalized for the astronomy corpus; no metrics are claimed yet.

## Frontend

```powershell
cd frontend
npm install
npm run build
```

The built assets in `frontend/dist` are served by FastAPI at `/`. The frontend reads `VITE_API_BASE` and `VITE_BASE` at build time; see `frontend/.env.example`.
