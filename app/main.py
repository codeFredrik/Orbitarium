"""
Chronicle - FastAPI Application
Provides SSE streaming chat endpoint, topic exploration metadata,
health check, input sanitization, rate limiting, and static UI delivery.
"""

import re
import json
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, Request, HTTPException, status
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.rag.embed import EmbeddingService
from app.rag.retrieve import HybridRetriever
from app.rag.rerank import RerankerService
from app.rag.generate import GenerationService

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preloads RAG models and index artifacts into memory during cold start."""
    print("[Chronicle] Booting up and pre-loading RAG models & index...")
    EmbeddingService.get_instance()
    HybridRetriever.get_instance()
    RerankerService.get_instance()
    print("[Chronicle] Cold start complete. Archives are open.")
    yield
    print("[Chronicle] Shutting down.")


app = FastAPI(
    title="Chronicle - World History RAG",
    description="A production-quality World History FAQ chatbot powered by hybrid retrieval and LLM fallback.",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=settings.MAX_INPUT_LENGTH)
    history: List[ChatMessage] = Field(default_factory=list)
    era: Optional[str] = "All"
    region: Optional[str] = "All"

    @field_validator("message")
    @classmethod
    def sanitize_message(cls, v: str) -> str:
        # Strip potential HTML tags and null/control characters
        clean = re.sub(r"<[^>]*>", "", v)
        clean = "".join(ch for ch in clean if ch.isprintable() or ch in ("\n", " "))
        clean = clean.strip()
        if not clean:
            raise ValueError("Inquiry must not be empty after sanitization.")
        return clean


STARTER_QUESTIONS = [
    {
        "question": "What factors triggered the Late Bronze Age collapse around 1200 BCE?",
        "era": "Ancient",
        "region": "Trans-regional",
    },
    {
        "question": "How did the Silk Road foster cultural exchange during the Tang Dynasty?",
        "era": "Medieval",
        "region": "East Asia",
    },
    {
        "question": "What led to the drafting of the Magna Carta in 1215 and what were its key clauses?",
        "era": "Medieval",
        "region": "Europe",
    },
    {
        "question": "How did the Gutenberg printing press accelerate the spread of the Protestant Reformation?",
        "era": "Early Modern",
        "region": "Europe",
    },
    {
        "question": "What were the administrative and religious policies of Akbar the Great in the Mughal Empire?",
        "era": "Early Modern",
        "region": "South Asia",
    },
    {
        "question": "What was the significance of the Haitian Revolution under Toussaint Louverture?",
        "era": "Modern",
        "region": "Americas",
    },
    {
        "question": "How did the Meiji Restoration transform Japanese society and industry?",
        "era": "Modern",
        "region": "East Asia",
    },
    {
        "question": "What precipitated the Berlin Conference of 1884 and the Scramble for Africa?",
        "era": "Modern",
        "region": "Sub-Saharan Africa",
    },
]


@app.get("/healthz")
async def health_check():
    """Health and diagnostic endpoint reporting index status and model configuration."""
    retriever = HybridRetriever.get_instance()
    reranker = RerankerService.get_instance()
    return {
        "status": "healthy",
        "app": "Chronicle",
        "total_chunks": len(retriever.metadata),
        "embedding_model": settings.EMBEDDING_MODEL_NAME,
        "reranker_model": reranker.model_name,
        "gemini_model": settings.GEMINI_MODEL,
        "gemini_fallback_model": settings.GEMINI_FALLBACK_MODEL,
        "gemini_configured": bool(settings.active_gemini_key),
        "is_space": settings.is_space,
        "offline_dev_mode": settings.is_offline_mode,
    }


@app.get("/api/topics")
async def get_topics():
    """Returns available eras, regions, starter questions, and mode flags."""
    retriever = HybridRetriever.get_instance()
    eras = sorted(list({c.get("era", "") for c in retriever.metadata if c.get("era")}))
    regions = sorted(list({c.get("region", "") for c in retriever.metadata if c.get("region")}))

    return {
        "eras": ["All"] + eras,
        "regions": ["All"] + regions,
        "starter_questions": STARTER_QUESTIONS,
        "total_chunks": len(retriever.metadata),
        "is_space": settings.is_space,
        "offline_dev_mode": settings.is_offline_mode,
    }


@app.post("/api/chat")
@limiter.limit(settings.RATE_LIMIT_GLOBAL)
@limiter.limit(settings.RATE_LIMIT_DAILY)
async def chat_endpoint(request: Request, body: ChatRequest):
    """
    Primary RAG chat endpoint with Server-Sent Events (SSE) streaming.
    Executes query rewrite, hybrid retrieval, cross-encoder rerank,
    relevance gating, and LLM provider fallback streaming.
    """
    user_query = body.message
    era_filter = body.era if body.era and body.era.lower() != "all" else None
    region_filter = body.region if body.region and body.region.lower() != "all" else None

    gen_service = GenerationService()
    retriever = HybridRetriever.get_instance()
    reranker = RerankerService.get_instance()

    # Convert history
    history_dicts = [{"role": m.role, "content": m.content} for m in body.history]

    async def sse_event_stream():
        try:
            # 1. Rewrite follow-up question into standalone query
            rewritten_query = await gen_service.rewrite_query(user_query, history_dicts)
            search_query = rewritten_query if rewritten_query else user_query

            # 2. Hybrid retrieval (Dense FAISS + Sparse BM25 + RRF)
            candidates = retriever.retrieve(
                query=search_query,
                era=era_filter,
                region=region_filter,
                top_k=settings.TOP_K_RETRIEVAL,
            )

            # 3. Cross-encoder reranking & relevance gating
            top_chunks, is_relevant, top_score = reranker.rerank(
                query=search_query,
                candidates=candidates,
                top_k=settings.TOP_K_RERANK,
                threshold=settings.RELEVANCE_THRESHOLD,
            )

            # 4. Stream response tokens via LLM generator
            async for event in gen_service.stream_chat(
                user_query=user_query,
                context_chunks=top_chunks,
                chat_history=history_dicts,
                is_grounded=is_relevant,
                rewritten_query=rewritten_query,
            ):
                event_name = event.get("event", "message")
                data_json = json.dumps(event.get("data", {}))
                yield f"event: {event_name}\ndata: {data_json}\n\n"

        except Exception as e:
            err_data = json.dumps({"message": f"Archive error: {str(e)}"})
            yield f"event: error\ndata: {err_data}\n\n"

    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# Serve root static index.html and static assets
@app.get("/")
async def serve_index():
    index_file = settings.STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return JSONResponse({"status": "Chronicle API is running. UI not found."})


# Mount static assets
if settings.STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=settings.STATIC_DIR), name="static")
