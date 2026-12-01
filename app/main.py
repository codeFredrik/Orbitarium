"""
RAG Engine - FastAPI Application
Provides SSE streaming chat endpoint, topic exploration metadata,
health check, input sanitization, rate limiting, and static UI delivery.
"""

import re
import json
import hashlib
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, Request, HTTPException, status, Response
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import ROOT_DIR, settings
from app.domain import get_domain
from app.rag.embed import EmbeddingService
from app.rag.retrieve import HybridRetriever, coerce_year
from app.rag.rerank import RerankerService
from app.rag.generate import GenerationService

domain = get_domain()

limiter = Limiter(key_func=get_remote_address)

# Precomputed 3D star map (scripts/build_map.py). Loaded once, kept in memory.
MAP_FILENAME = "map.json"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
_MAP_CACHE: Dict[str, Any] = {"data": None, "etag": None, "loaded": False}


def _load_map() -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Load map.json once, caching its parsed payload and file-hash ETag."""
    if _MAP_CACHE["loaded"]:
        return _MAP_CACHE["data"], _MAP_CACHE["etag"]

    map_path = settings.DATA_DIR / MAP_FILENAME
    if not map_path.exists():
        return None, None

    raw = map_path.read_bytes()
    etag = f'"{hashlib.sha256(raw).hexdigest()}"'
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid map file {map_path}: {exc}") from exc

    _MAP_CACHE.update({"data": data, "etag": etag, "loaded": True})
    return data, etag


def _etag_matches(if_none_match: Optional[str], etag: str) -> bool:
    """Return True when an If-None-Match header matches the current ETag."""
    if not if_none_match:
        return False
    for candidate in if_none_match.split(","):
        candidate = candidate.strip()
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate == etag:
            return True
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preloads RAG models and index artifacts into memory during cold start."""
    print(f"[{domain.app.name}] Booting up and pre-loading RAG models & index...")
    EmbeddingService.get_instance()
    HybridRetriever.get_instance()
    RerankerService.get_instance()
    _load_map()
    print(f"[{domain.app.name}] Cold start complete. Archives are open.")
    yield
    print(f"[{domain.app.name}] Shutting down.")


app = FastAPI(
    title=f"{domain.app.name} - {domain.app.tagline}",
    description=domain.app.description,
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Middleware: only the configured browser origins may call the API.
# Credentials are disabled because the API is stateless and key-less in the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=settings.MAX_INPUT_LENGTH)
    history: List[ChatMessage] = Field(default_factory=list)
    # Facet filters keyed by the domain facet key (e.g. category, agency).
    filters: Dict[str, str] = Field(default_factory=dict)
    year_min: Optional[int] = None
    year_max: Optional[int] = None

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

    @field_validator("filters")
    @classmethod
    def validate_filters(cls, v: Dict[str, str]) -> Dict[str, str]:
        """Reject unknown facet keys/values and normalize to canonical values."""
        facet_by_key = {facet.key: facet for facet in domain.facets}
        valid_keys = ", ".join(facet_by_key)

        cleaned: Dict[str, str] = {}
        for raw_key, raw_value in (v or {}).items():
            key = str(raw_key).strip()
            if key not in facet_by_key:
                raise ValueError(
                    f"Unknown filter '{key}'. Valid filter keys: {valid_keys}."
                )

            value = "" if raw_value is None else str(raw_value).strip()
            if not value or value.lower() == "all":
                continue

            allowed = {
                facet_value.value.lower(): facet_value.value
                for facet_value in facet_by_key[key].values
            }
            if value.lower() not in allowed:
                raise ValueError(
                    f"Unknown value '{value}' for filter '{key}'. "
                    f"Valid values: {', '.join(sorted(allowed.values()))}."
                )
            cleaned[key] = allowed[value.lower()]

        return cleaned

    @model_validator(mode="after")
    def validate_year_range(self) -> "ChatRequest":
        if (
            self.year_min is not None
            and self.year_max is not None
            and self.year_min > self.year_max
        ):
            raise ValueError("year_min must be less than or equal to year_max.")
        return self


STARTER_QUESTIONS = domain.starter_questions_as_dicts()


@app.get("/healthz")
async def health_check():
    """Health and diagnostic endpoint reporting index status and model configuration."""
    retriever = HybridRetriever.get_instance()
    reranker = RerankerService.get_instance()
    map_data, _ = _load_map()
    return {
        "status": "healthy",
        "app": domain.app.name,
        "total_chunks": len(retriever.metadata),
        "map": map_data is not None,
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
    """
    Returns available starters, facets, and mode flags.

    ``eras``/``regions`` are retained for backwards compatibility but are always
    lists (possibly empty) even when the active domain does not use them. Each
    facet value is annotated with its chunk ``count`` and ``year_range`` spans
    the non-null years present in the corpus.
    """
    retriever = HybridRetriever.get_instance()
    metadata = retriever.metadata

    eras = sorted({c.get("era") for c in metadata if c.get("era")})
    regions = sorted({c.get("region") for c in metadata if c.get("region")})

    facets: List[Dict[str, Any]] = []
    for facet in domain.facets:
        facet_dict = facet.model_dump()
        counts: Dict[str, int] = {}
        for chunk in metadata:
            value = chunk.get(facet.metadata_field)
            if value:
                key = str(value).lower()
                counts[key] = counts.get(key, 0) + 1
        for facet_value in facet_dict.get("values", []):
            facet_value["count"] = counts.get(str(facet_value["value"]).lower(), 0)
        facets.append(facet_dict)

    years = [
        year
        for year in (coerce_year(c.get(settings.YEAR_FIELD)) for c in metadata)
        if year is not None
    ]
    year_range = [min(years), max(years)] if years else [None, None]

    return {
        "eras": ["All"] + eras,
        "regions": ["All"] + regions,
        "starter_questions": STARTER_QUESTIONS,
        "app": domain.app.model_dump(),
        "facets": facets,
        "year_range": year_range,
        "total_chunks": len(metadata),
        "is_space": settings.is_space,
        "offline_dev_mode": settings.is_offline_mode,
    }


@app.get("/api/map")
async def get_map(request: Request):
    """
    Returns the precomputed 3D chunk map.

    The payload is loaded once at startup and served with a one-hour public
    cache and a strong ETag derived from the file hash; If-None-Match is honored
    with a 304 response.
    """
    map_data, etag = _load_map()
    if map_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Map data is not available. Generate it first with "
                "`python scripts/build_map.py`."
            ),
        )

    headers = {
        "Cache-Control": "public, max-age=3600",
        "ETag": etag,
    }
    if _etag_matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)

    return JSONResponse(content=map_data, headers=headers)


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

    # Bind validated request filters by facet key to each facet's
    # metadata_field for retrieval (never a literal field name).
    facet_by_key = {facet.key: facet for facet in domain.facets}
    facet_filters: Dict[str, str] = {
        facet_by_key[key].metadata_field: value
        for key, value in body.filters.items()
    }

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
                filters=facet_filters,
                top_k=settings.TOP_K_RETRIEVAL,
                year_min=body.year_min,
                year_max=body.year_max,
            )

            # 3. Cross-encoder reranking & relevance gating
            top_chunks, is_relevant, top_score = reranker.rerank(
                query=search_query,
                candidates=candidates,
                top_k=settings.TOP_K_RERANK,
                threshold=settings.RELEVANCE_THRESHOLD,
                max_chunks_per_article=settings.MAX_CHUNKS_PER_ARTICLE,
            )

            # 4. Stream sources first, then the response tokens via LLM generator
            async for event in gen_service.stream_chat(
                user_query=user_query,
                context_chunks=top_chunks,
                chat_history=history_dicts,
                is_grounded=is_relevant,
                rewritten_query=rewritten_query,
                filters=facet_filters,
                year_min=body.year_min,
                year_max=body.year_max,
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


# Serve the built Vite app at / when available, otherwise retain the legacy UI.
@app.get("/")
async def serve_index():
    frontend_index = FRONTEND_DIST_DIR / "index.html"
    if frontend_index.is_file():
        return FileResponse(frontend_index)

    static_index = settings.STATIC_DIR / "index.html"
    if static_index.is_file():
        return FileResponse(static_index)
    return JSONResponse({"status": f"{domain.app.name} API is running. UI not found."})


# Keep the old static UI available as a fallback. API routes are registered
# above these mounts so they retain priority over the built frontend files.
if settings.STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=settings.STATIC_DIR), name="static")

if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=FRONTEND_DIST_DIR / "assets"),
        name="frontend-assets",
    )

if FRONTEND_DIST_DIR.is_dir():
    # Serve top-level build files such as favicon.svg after API and asset routes.
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIST_DIR),
        name="frontend-files",
    )
