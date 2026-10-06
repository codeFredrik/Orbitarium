---
title: Chronicle - World History RAG
emoji: 📜
colorFrom: yellow
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---

# Chronicle — World History FAQ Chatbot & Archival Assistant

**Chronicle** is a production-quality Retrieval-Augmented Generation (RAG) system and scholarly archival assistant specializing exclusively in world history—from ancient civilizations through the modern era.

Deployed as a [Hugging Face Docker Space](https://huggingface.co/spaces), Chronicle combines hybrid dense-sparse retrieval, cross-encoder reranking, Google Gemini Flash LLM generation via its OpenAI-compatible endpoint, strict quota protection, and an authentic illuminated manuscript parchment user interface written in pure CSS and vanilla JavaScript.

---

## 🏛️ System Architecture

```
+---------------------------------------------------------------------------------------+
|                                    CHRONICLE ARCHITECTURE                             |
+---------------------------------------------------------------------------------------+
|                                                                                       |
|   +-------------------+      GET /api/topics      +-------------------------------+   |
|   |   Client (UI)     | <-----------------------> |    FastAPI Backend            |   |
|   |  - Parchment CSS  |                           |   - SlowAPI Rate Limiter      |   |
|   |  - Illuminated    |      POST /api/chat       |     (9/min global, 30/day IP) |   |
|   |  - SSE Streaming  | ------------------------> |   - Input Sanitization        |   |
|   |  - Hover Cards    | <------------------------ |   - Query Rewrite Pipeline    |   |
|   +-------------------+     (SSE Stream + Data)   +---------------+---------------+   |
|                                                                   |                   |
|                                                       +-----------v-----------+       |
|                                                       | Hybrid Retriever      |       |
|                                                       | - FAISS Dense (BGE)   |       |
|                                                       | - BM25 Sparse         |       |
|                                                       | - RRF Merge (Top 20)  |       |
|                                                       +-----------+-----------+       |
|                                                                   |                   |
|                                                       +-----------v-----------+       |
|                                                       | Cross-Encoder Rerank  |       |
|                                                       | - BGE Reranker Base   |       |
|                                                       | - Relevance Gate      |       |
|                                                       +-----------+-----------+       |
|                                                                   | (Top 4 Chunks)    |
|                                                       +-----------v-----------+       |
|                                                       | Gemini LLM Generator  |       |
|                                                       | - LRU In-Memory Cache |       |
|                                                       | - gemini-3.8-flash    |       |
|                                                       | - gemini-3.5-flash    |       |
|                                                       | - 1-Retry with Backoff|       |
|                                                       +-----------------------+       |
+---------------------------------------------------------------------------------------+
```

---

## 📜 Key Capabilities & Guardrails

1. **Strict Historical Grounding**: Answers are synthesized exclusively from verified source passages. Factual assertions include inline bracket citations (`[1]`, `[2]`) linked directly to primary context chunks.
2. **Neutral Scholarly Stance on Contested Debates**: For debates such as the causes of the Late Bronze Age Collapse or the Classic Maya Collapse, Chronicle presents multi-faceted archaeological and historical theories without bias.
3. **Relevance Gating**: If the highest reranker score falls below the calibrated threshold (`0.15`), Chronicle gracefully returns:
   > *"I have searched my historical annals, but this lies beyond the records currently in my archives..."*
4. **In-Theme Refusal for Off-Topic Inquiries**: Inquiries unrelated to human history are politely refused:
   > *"That lies beyond my archives. I am Chronicle, chronicler of world history from ancient civilizations to the modern era..."*
5. **Quota Protection & Resting Archives**:
   - In-memory thread-safe LRU cache for repeated questions.
   - Global rate limiter below 10 requests/minute and per-IP daily cap of 30 requests.
   - Max output tokens limited to 600, context bounded to top 4 chunks.
   - On 429/5xx/timeout after retry, streams in-theme message: *"The archives are resting, return shortly."*
6. **Offline Dev Mode**: If no API key is provided and running outside a Hugging Face Space (`SPACE_ID` unset), Chronicle operates in local extractive diagnostic mode clearly labelled in the UI.

---

## 🎨 User Interface Design

The frontend is built with **zero external CSS frameworks** or JavaScript libraries:
- **Palette**: Parchment (`#f1e4c3`), deep parchment (`#e3d0a4`), ink (`#2b1d0e`), sepia (`#6b4f2a`), wax-seal red (`#8c1c13`), gold leaf (`#b8860b`).
- **Typography**: Google Fonts (`Cormorant Garamond`, `EB Garamond`, `Caveat`).
- **Illuminated Manuscripts**: First letters of replies are rendered with rubricated gold-bordered drop caps.
- **Micro-Interactions**: Animated inline-SVG feather quill typing indicator, ink-bleed streaming animation, and interactive citation popover cards on hover.
- **Accessibility & Responsiveness**: Fully responsive from 1440px desktop to 360px mobile viewports; WCAG AA contrast compliant; supports `prefers-reduced-motion`.

---

## 🚀 Running Locally

1. **Clone & Virtual Environment**:
   ```bash
   git clone <repo-url>
   cd Historychat
   uv venv --python 3.11 .venv
   .venv\Scripts\activate
   uv pip install -r requirements.txt
   ```

2. **Environment Variables**:
   Copy `.env.example` to `.env` and set your `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```

3. **Start Server**:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 7860 --reload
   ```
   Open `http://localhost:7860` in your browser.

---

## 🧪 Testing & Evaluation

- **Unit & Integration Suite**:
  ```bash
  pytest -v
  ```
- **Evaluation Benchmark (Capped at 15 real LLM calls)**:
  ```bash
  python scripts/evaluate.py
  ```

---

## 📄 License & Attribution

Historical content curated from Wikipedia articles under [Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/).
