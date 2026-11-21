# AGENTS.md — Orbitarium (Space/Astronomy RAG Librarian)

> **Context**: This project is pivoting from *Chronicle* (world-history RAG) to **Orbitarium** — a space/astronomy librarian with a 3D interactive frontend. The RAG architecture (hybrid FAISS+BM25, RRF merge, cross-encoder rerank, relevance gate, query rewriter, Gemini streaming, LRU cache, SlowAPI) is preserved.

---

## 1. Project Description

**Orbitarium** is a production-quality Retrieval-Augmented Generation (RAG) system and scholarly space librarian specializing exclusively in astronomy, astrophysics, cosmology, planetary science, and space exploration history — from ancient stargazing through modern missions. It combines hybrid dense-sparse retrieval, cross-encoder reranking, Google Gemini Flash LLM generation via OpenAI-compatible endpoint, strict quota protection, and a 3D interactive starfield/planetary frontend written in vanilla JavaScript with Three.js. Answers are synthesized exclusively from verified source passages (NASA, ESA, peer-reviewed summaries, mission archives) with inline bracket citations `[1]`, `[2]` linked directly to context chunks.

---

## 2. Commands (Windows PowerShell, .venv)

```powershell
# 1. Create & activate venv
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1

# 2. Install deps
uv pip install -r requirements.txt

# 3. Run server (port 7860)
uvicorn app.main:app --host 127.0.0.1 --port 7860 --reload

# 4. Run tests
pytest -v

# 5. Run evaluation benchmark (capped at 15 live LLM calls)
python scripts/evaluate.py

# 6. Ingest new corpus (fetches from Wikipedia/NASA/ESA, builds FAISS+BM25)
python scripts/ingest.py --workers 10 --max-chunks 12
```

---

## 3. Module Map

| Path | Purpose |
|------|---------|
| `app/main.py` | FastAPI entrypoint: SSE `/api/chat`, `/api/topics`, `/healthz`, static serving, rate limiting, input sanitization |
| `app/config.py` | Pydantic Settings: all env-configurable params (models, thresholds, k-values, rate limits, paths) |
| `app/__init__.py` | Package marker |
| `app/rag/__init__.py` | Package marker |
| `app/rag/embed.py` | EmbeddingService (singleton): BGE embedding with query instruction prefix, CPU-only |
| `app/rag/retrieve.py` | HybridRetriever (singleton): FAISS dense + BM25 sparse + RRF merge, era/region filtering |
| `app/rag/rerank.py` | RerankerService (singleton): BAAI/bge-reranker-base cross-encoder, sigmoid norm, relevance gate |
| `app/rag/generate.py` | GenerationService: query rewrite, LRU cache (200), Gemini streaming w/ 1-retry fallback, offline mode |
| `app/rag/prompts.py` | System prompts (persona, rewrite), refusal texts, context formatter, chat message builder |
| `scripts/ingest.py` | Corpus pipeline: fetch Wikipedia/NASA/ESA → section/chunk → embed (BGE) → FAISS + BM25 → serialize to `data/` |
| `scripts/evaluate.py` | Benchmark: 30 test cases (standard, contested, off-topic, ungrounded); hit rate, citation, refusal metrics |
| `scripts/test_live_5.py` | Smoke test: 5 live queries (fact, contested, follow-up, fabricated, off-topic) |
| `scripts/verify_browser.py` | Playwright automation: desktop/mobile screenshots, SSE streaming, citations, multi-turn |
| `static/index.html` | 3D starfield/planetary UI (Three.js), era/region chips, citation popovers, illuminated drop caps |
| `static/css/style.css` | Manuscript/astronomy theme: parchment palette, gold accents, animations, responsive, prefers-reduced-motion |
| `static/js/app.js` | SSE client, chat state, citation hover popovers, markdown formatting, starter cards, regenerate/copy |
| `config/seed_topics.yaml` | 250+ curated astronomy/space topics (missions, objects, scientists, eras, regions) with metadata |
| `tests/test_rag.py` | Unit tests: BGE prefix, tokenizer, sigmoid, off-topic detector, context format, retriever/reranker smoke |
| `tests/test_api.py` | Integration tests: `/healthz`, `/api/topics`, `/api/chat` (off-topic refusal, historical query, validation) |
| `data/metadata.json` | Serialized chunk corpus (title, section, url, era, region, approx_years, text, id) — **never hand-edit** |
| `data/index.faiss` | FAISS IndexFlatIP (dense vectors) — **never hand-edit** |
| `data/bm25.pkl` | Pickled BM25Okapi + tokenized corpus — **never hand-edit** |
| `requirements.txt` | Python deps (fastapi, uvicorn, sentence-transformers, faiss-cpu, rank-bm25, openai, slowapi, etc.) |
| `.env.example` | Template for `GEMINI_API_KEY`, model names, thresholds, k-values, rate limits |
| `Dockerfile` | HF Space build: pre-caches models, copies app/static/config/data, runs uvicorn on 7860 |
| `DEPLOY.md` | Step-by-step HF Docker Space deployment guide |

---

## 4. Edit Rules

1. **Never hand-edit files in `data/`** — they are generated artifacts from `scripts/ingest.py`.
2. **Run `pytest -v` after every change** — CI gate.
3. **One logical change per commit** — atomic, reviewable.
4. **No new dependencies without adding to `requirements.txt`** — keep lockfile reproducible.
5. **All domain-specific content must live in config files, not hardcoded in logic**:
   - Era/region taxonomy → `config/seed_topics.yaml` (and derived in `data/metadata.json`)
   - Persona prompt & refusal texts → `app/rag/prompts.py` (constants, not inline strings)
   - Seed topics / starter questions → `config/seed_topics.yaml` + `app/main.py:STARTER_QUESTIONS`
   - Off-topic patterns → `app/rag/generate.py:OFF_TOPIC_PATTERNS`
   - Evaluation test cases → `scripts/evaluate.py:EVAL_TEST_CASES`
   - Live test queries → `scripts/test_live_5.py`
   - Metadata field names (`era`, `region`, `approx_years`, `title`, `section`, `url`) → defined in `scripts/ingest.py` and consumed everywhere

---

## 5. Domain-Coupled Files (History-Specific Content)

| File | Approx. Lines | Coupled Content |
|------|---------------|-----------------|
| `app/rag/prompts.py` | 9–44, 35–44 | `CHRONICLE_SYSTEM_PROMPT` (persona: "venerable scholarly archivist of world history"), `OFF_TOPIC_REFUSAL_TEXT`, `UNGROUNDED_REFUSAL_TEXT` — all history-themed |
| `app/main.py` | 85–126 | `STARTER_QUESTIONS` — 8 history-specific Qs with `era`/`region` (Late Bronze Age, Silk Road, Magna Carta, Gutenberg, Akbar, Haitian Revolution, Meiji, Berlin Conference) |
| `app/main.py` | 148–162 | `/api/topics` returns eras/regions derived from `metadata.json` (`Ancient`, `Medieval`, `Early Modern`, `Modern` + regions) |
| `app/rag/generate.py` | 31–46, 154–168, 171–185 | `OFF_TOPIC_PATTERNS` (python, javascript, weather, recipe, crypto, stocks); off-topic refusal streaming; ungrounded refusal streaming |
| `app/rag/retrieve.py` | 119–124 | Era/region filtering logic using `chunk.get("era")`, `chunk.get("region")` |
| `app/rag/rerank.py` | 65–66 | Cross-encoder pair format: `Title: {c['title']} \| Section: {c['section']}\n{c['text']}` |
| `app/rag/prompts.py` | 47–68, 71–98 | `format_context()` includes `era`/`region` in metadata; `build_chat_messages()` injects "HISTORICAL CONTEXT PASSAGES" |
| `scripts/ingest.py` | 41–57, 220–230 | `DISCARD_SECTIONS` (See also, References, etc.); chunk dict includes `era`, `region`, `approx_years` from seed YAML |
| `config/seed_topics.yaml` | 1–1616 | 250+ entries with `title`, `wiki_page`, `era` (Ancient/Medieval/Early Modern/Modern), `region` (8 values), `approx_years` |
| `scripts/evaluate.py` | 39–256 | `EVAL_TEST_CASES`: 30 cases with `expected_topic`, `type` (standard/contested/off_topic/ungrounded), `era` |
| `scripts/test_live_5.py` | 80–109 | 5 live queries: Hammurabi (fact), Late Bronze Age (contested), Augustus follow-up, Martian invasion (fabricated), Python code (off-topic) |
| `tests/test_rag.py` | 48–56, 58–82, 96–110 | Off-topic detector assertions (python, cake, super bowl); context format expects `era`/`region`; reranker smoke uses Rome vs Baking |
| `tests/test_api.py` | 34–37, 41–55, 58–73 | `/api/topics` asserts `Ancient`/`Medieval` eras; off-topic test uses Python code; historical test uses Hammurabi + `Near East & North Africa` |
| `static/index.html` | 49–52, 82–87, 94–103, 119–132 | Header title "CHRONICLE", subtitle "Annals of World History", era chips (All/Ancient/Medieval/Early Modern/Modern), region dropdown (8 values), welcome folio text |
| `static/css/style.css` | 130–136, 158–170 | Header title "CHRONICLE", offline dev badge text, color palette (parchment/seal-red/gold-leaf) |
| `static/js/app.js` | 79–81, 91–93, 116, 321–322 | Starter card meta shows `era`/`region`; folio scribe "Chronicle • Archivist"; copy/regenerate buttons |

---

## 6. Hardcoded Values to Extract (Found in Code, Not Config)

| Value | Location | Suggested Config Key |
|-------|----------|----------------------|
| `BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "` | `app/rag/embed.py:20` | `BGE_QUERY_PREFIX` |
| `RRF_K = 60` (default in `retrieve()`, overrideable) | `app/rag/retrieve.py:88` | `RRF_K` (already in `.env.example`) |
| `RELEVANCE_THRESHOLD = 0.15` | `app/config.py:23` / `.env.example:18` | Already configurable ✓ |
| `TOP_K_RETRIEVAL = 20` | `app/config.py:24` / `.env.example:21` | Already configurable ✓ |
| `TOP_K_RERANK = 4` | `app/config.py:25` / `.env.example:22` | Already configurable ✓ |
| `MAX_TOKENS = 600` | `app/config.py:27` / `.env.example:23` | Already configurable ✓ |
| `QueryLRUCache(capacity=200)` (module-level) | `app/rag/generate.py:73` | `QUERY_CACHE_CAPACITY` |
| `RATE_LIMIT_GLOBAL = "9/minute"` | `app/config.py:37` / `.env.example:26` | Already configurable ✓ |
| `RATE_LIMIT_DAILY = "30/day"` | `app/config.py:38` / `.env.example:27` | Already configurable ✓ |
| `MAX_INPUT_LENGTH = 500` | `app/config.py:39` | `MAX_INPUT_LENGTH` |
| `OFF_TOPIC_PATTERNS` list (38 strings) | `app/rag/generate.py:33–38` | Move to `config/off_topic_patterns.yaml` |
| `RESTING_ARCHIVES_MESSAGE = "The archives are resting, return shortly."` | `app/rag/generate.py:31` | `RESTING_MESSAGE` (themed for Orbitarium) |
| `torch.set_num_threads(4)` (embed/rerank) | `app/rag/embed.py:27`, `app/rag/rerank.py:31` | `TORCH_NUM_THREADS` |
| `batch_size=32` (embed_passages) | `app/rag/embed.py:52` | `EMBED_BATCH_SIZE` |
| `target_words=320, overlap_words=45, min_words=35` (chunking) | `scripts/ingest.py:148–152` | `CHUNK_TARGET_WORDS`, `CHUNK_OVERLAP_WORDS`, `CHUNK_MIN_WORDS` |
| `max_chunks_per_topic=14` (ingest default) | `scripts/ingest.py:205, 247` | `MAX_CHUNKS_PER_TOPIC` |
| `35.0` timeout, `max_retries=0` (OpenAI client) | `app/rag/generate.py:90–91` | `GEMINI_TIMEOUT`, `GEMINI_MAX_RETRIES` |
| `temperature=0.2` (generation), `0.0` (rewrite) | `app/rag/generate.py:122, 283` | `GEMINI_TEMPERATURE`, `REWRITE_TEMPERATURE` |
| `delay=2.0` (fallback retry backoff) | `app/rag/generate.py:270` | `FALLBACK_RETRY_DELAY` |
| `4.5s` sleep between eval LLM calls | `scripts/evaluate.py:353` | `EVAL_CALL_DELAY` |
| `15` max LLM calls in eval | `scripts/evaluate.py:272` | `EVAL_MAX_LLM_CALLS` |

---

### 5-Line Riskiest Coupling Points Summary

1. **Persona & refusal texts hardcoded in `app/rag/prompts.py`** — "Chronicle", "historical annals", "world history" appear in 3 constants; must be fully rewritten for Orbitarium's space-librarian voice.
2. **Era/region taxonomy baked into `config/seed_topics.yaml` (250+ entries) and `data/metadata.json`** — retrieval filtering, `/api/topics`, starter cards, and eval cases all depend on `Ancient|Medieval|Early Modern|Modern` + 8 regions; pivot requires new taxonomy (e.g., `Solar System`, `Deep Space`, `Cosmology`, `Missions`).
3. **Off-topic patterns list in `app/rag/generate.py:33–38`** — 38 history-irrelevant keywords (python, recipe, crypto) gate off-topic refusal; space version needs astronomy-relevant negatives (astrology, UFO conspiracy, flat earth, horoscopes).
4. **Evaluation & live test cases in `scripts/evaluate.py` and `scripts/test_live_5.py`** — 30+ test queries, expected topics, and assertions are history-specific; must be replaced with astronomy benchmarks before CI passes.
5. **Frontend copy in `static/index.html` and `static/js/app.js`** — "CHRONICLE", "Annals of World History", "Chief Chronicler", "Historical Archives", era chips, region dropdown, welcome folio text — all user-visible strings tied to history theme; 3D frontend swap must replace these.