"""
RAG Engine - Gemini LLM Generation & Quota Protection Router
Streams tokens via Server-Sent Events (SSE) using Google Gemini's
OpenAI-compatible endpoint (https://generativelanguage.googleapis.com/v1beta/openai/).
Includes in-memory LRU cache for repeated inquiries, 1-retry with backoff,
graceful in-theme quota exhaustion handling, and offline dev mode gating.
"""

import os
import re
import asyncio
from collections import OrderedDict
from typing import List, Dict, Any, AsyncGenerator, Optional
from openai import AsyncOpenAI

# Inject system certificate store for Windows SSL reliability
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from app.config import settings
from app.domain import get_domain
from app.rag.prompts import (
    build_chat_messages,
    build_rewrite_messages,
    OFF_TOPIC_REFUSAL_TEXT,
    UNGROUNDED_REFUSAL_TEXT,
)
from app.rag.guard import designators_supported

_domain = get_domain()

RESTING_ARCHIVES_MESSAGE = _domain.refusal_service_down

OFF_TOPIC_PATTERNS = list(_domain.off_topic_keywords)


def is_clearly_off_topic(query: str) -> bool:
    q = query.lower()
    for pattern in OFF_TOPIC_PATTERNS:
        if pattern in q:
            return True
    return False


def build_sources_payload(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Builds the structured source list emitted by the SSE ``sources`` event.

    Keys are stable for the Orbitarium corpus (category/agency/year/image_url).
    ``id`` is the 1-indexed citation marker used in the answer body while
    ``chunk_id`` identifies the underlying metadata row.
    """
    payload: List[Dict[str, Any]] = []
    for idx, chunk in enumerate(chunks):
        payload.append(
            {
                "id": chunk.get("citation_id", idx + 1),
                "chunk_id": chunk.get("id"),
                "title": chunk.get("title", ""),
                "section": chunk.get("section", ""),
                "url": chunk.get("url", ""),
                "category": chunk.get("category", ""),
                "agency": chunk.get("agency", ""),
                "year": chunk.get("year"),
                "image_url": chunk.get("image_url", ""),
                "score": round(float(chunk.get("rerank_score", 0.0)), 3),
            }
        )
    return payload


class QueryLRUCache:
    """Thread-safe in-memory LRU cache for identical inquiries to protect API quota."""
    def __init__(self, capacity: int = settings.QUERY_CACHE_CAPACITY):
        self.capacity = capacity
        self.cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            return None

    async def put(self, key: str, value: Dict[str, Any]) -> None:
        async with self._lock:
            if key in self.cache:
                self.cache.move_to_end(key)
            self.cache[key] = value
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)


# Module-level cache singleton
query_cache = QueryLRUCache(capacity=settings.QUERY_CACHE_CAPACITY)


class GenerationService:
    def __init__(self):
        self.primary_model = settings.GEMINI_MODEL
        self.fallback_model = settings.GEMINI_FALLBACK_MODEL
        self.base_url = settings.GEMINI_BASE_URL
        self.api_key = settings.active_gemini_key

    def get_client(self) -> Optional[AsyncOpenAI]:
        key = settings.active_gemini_key
        if not key or key == "your_gemini_api_key_here":
            return None
        return AsyncOpenAI(
            base_url=self.base_url,
            api_key=key,
            timeout=35.0,
            max_retries=0,  # We handle explicit single retry with backoff ourselves
        )

    async def rewrite_query(
        self,
        latest_query: str,
        chat_history: List[Dict[str, str]],
    ) -> str:
        """
        Rewrites conversational follow-up questions into standalone search queries.
        Falls back cleanly to pronoun substitution if API is unavailable.
        """
        if not chat_history or len(chat_history) < 2:
            return latest_query

        client = self.get_client()
        if not client:
            low = latest_query.lower()
            if any(p in low for p in [" he ", " she ", " it ", " they ", " his ", " her ", " their ", " this "]):
                last_user = next((t["content"] for t in reversed(chat_history) if t.get("role") == "user"), "")
                if last_user:
                    return f"{last_user} - {latest_query}"
            return latest_query

        messages = build_rewrite_messages(latest_query, chat_history)
        for model_name in [self.primary_model, self.fallback_model]:
            try:
                response = await client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    max_tokens=60,
                    temperature=0.0,
                )
                rewritten = response.choices[0].message.content
                if rewritten and len(rewritten.strip()) < 200:
                    return rewritten.strip().strip('"\'')
            except Exception:
                continue

        return latest_query

    async def stream_chat(
        self,
        user_query: str,
        context_chunks: List[Dict[str, Any]],
        chat_history: List[Dict[str, str]],
        is_grounded: bool = True,
        rewritten_query: Optional[str] = None,
        filters: Optional[Dict[str, str]] = None,
        year_min: Optional[int] = None,
        year_max: Optional[int] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Streams response chunks with quota protection, LRU caching,
        and graceful in-theme error handling.
        """
        # 1. Yield query rewrite event for UI transparency
        if rewritten_query and rewritten_query != user_query:
            yield {
                "event": "query_rewrite",
                "data": {"rewritten_query": rewritten_query}
            }

        # 2. Check for clear off-topic inquiries
        if is_clearly_off_topic(user_query):
            yield {"event": "status", "data": {"text": _domain.status_off_topic}}
            await asyncio.sleep(0.04)
            for word in OFF_TOPIC_REFUSAL_TEXT.split(" "):
                yield {"event": "token", "data": {"text": word + " "}}
                await asyncio.sleep(0.015)
            yield {
                "event": "done",
                "data": {
                    "sources": [],
                    "model": "guardrail",
                    "status": "refused_off_topic"
                }
            }
            return

        # 3. Check relevance gate
        if not is_grounded or not context_chunks:
            yield {"event": "status", "data": {"text": _domain.status_ungrounded}}
            await asyncio.sleep(0.04)
            for word in UNGROUNDED_REFUSAL_TEXT.split(" "):
                yield {"event": "token", "data": {"text": word + " "}}
                await asyncio.sleep(0.015)
            yield {
                "event": "done",
                "data": {
                    "sources": [],
                    "model": "relevance-gate",
                    "status": "ungrounded_rejected"
                }
            }
            return

        # 3b. Entity check: a high rerank score must not let an invented
        # designator (e.g. "Luna 47") through. This runs before the cache
        # lookup, so cached answers cannot bypass it either.
        if settings.ENTITY_CHECK_ENABLED:
            entities_ok, missing_designators = designators_supported(
                user_query, context_chunks
            )
            if not entities_ok:
                print(
                    f"[Guard] Entity check refused query={user_query!r} "
                    f"missing_designators={missing_designators}"
                )
                yield {"event": "status", "data": {"text": _domain.status_ungrounded}}
                await asyncio.sleep(0.04)
                for word in UNGROUNDED_REFUSAL_TEXT.split(" "):
                    yield {"event": "token", "data": {"text": word + " "}}
                    await asyncio.sleep(0.015)
                yield {
                    "event": "done",
                    "data": {
                        "sources": [],
                        "model": "entity-check",
                        "status": "ungrounded_rejected",
                    },
                }
                return

        # 4. Build the structured source payload once per grounded response
        sources_payload = build_sources_payload(
            context_chunks[: settings.TOP_K_RERANK]
        )

        # 5. Check LRU cache for identical queries (scope includes filters/years)
        filter_signature = ",".join(
            f"{key}={value}" for key, value in sorted((filters or {}).items())
        )
        cache_key = (
            f"{user_query.strip().lower()}|{filter_signature}"
            f"|{year_min}|{year_max}"
        )
        cached_result = await query_cache.get(cache_key)
        if cached_result:
            # Cache hits must still announce their sources before any token.
            yield {
                "event": "sources",
                "data": cached_result.get("source_payload", sources_payload),
            }
            yield {"event": "status", "data": {"text": _domain.status_cached}}
            await asyncio.sleep(0.03)
            # Stream cached tokens smoothly
            cached_text = cached_result["text"]
            for chunk in cached_text.split(" "):
                yield {"event": "token", "data": {"text": chunk + " "}}
                await asyncio.sleep(0.01)
            yield {
                "event": "done",
                "data": {
                    "sources": cached_result["sources"],
                    "model": f"{cached_result['model']} (cached)",
                    "status": "success",
                }
            }
            return

        # 6. Announce sources before the first token of a fresh response
        yield {"event": "sources", "data": sources_payload}

        # 7. Format the legacy `done` source list (unchanged event shape)
        sources = [
            {
                "citation_id": c.get("citation_id", idx + 1),
                "title": c.get("title", ""),
                "section": c.get("section", ""),
                "url": c.get("url", ""),
                "era": c.get("era", ""),
                "region": c.get("region", ""),
                "approx_years": c.get("approx_years", ""),
                "score": round(float(c.get("rerank_score", 0.0)), 3),
            }
            for idx, c in enumerate(context_chunks[: settings.TOP_K_RERANK])
        ]

        # 8. Check if offline dev mode applies
        if settings.is_offline_mode:
            yield {
                "event": "status",
                "data": {"text": "Synthesizing answer in offline dev mode..."}
            }
            diagnostic_answer = self._synthesize_grounded_answer(user_query, context_chunks)
            for word in diagnostic_answer.split(" "):
                yield {"event": "token", "data": {"text": word + " "}}
                await asyncio.sleep(0.015)
            yield {
                "event": "done",
                "data": {
                    "sources": sources,
                    "model": "offline-dev-mode",
                    "status": "success"
                }
            }
            return

        # 9. Live Gemini Generation with 1 retry on 429/5xx/timeout
        client = self.get_client()
        if not client:
            if context_chunks:
                # No live client, but the archive evidence is still usable.
                yield {"event": "status", "data": {"text": _domain.degraded_note}}
                async for event in self._stream_text(
                    self._degraded_answer(user_query, context_chunks)
                ):
                    yield event
                yield {
                    "event": "done",
                    "data": {
                        "sources": sources,
                        "model": "archive-fallback",
                        "status": "degraded_offline",
                    },
                }
                return
            # Service-down refusal is reserved for an empty archive context.
            for word in RESTING_ARCHIVES_MESSAGE.split(" "):
                yield {"event": "token", "data": {"text": word + " "}}
                await asyncio.sleep(0.02)
            yield {
                "event": "done",
                "data": {
                    "sources": [],
                    "model": "rest",
                    "status": "missing_credentials"
                }
            }
            return

        messages = build_chat_messages(user_query, context_chunks[:settings.TOP_K_RERANK], chat_history)
        yield {"event": "status", "data": {"text": _domain.status_generating}}

        accumulated_tokens = []
        active_model = self.primary_model
        generation_success = False

        # Attempt primary model, then retry once with backoff and fallback model
        attempts = [
            {"model": self.primary_model, "delay": 0.0},
            {"model": self.fallback_model, "delay": 2.0},
        ]

        for attempt in attempts:
            if attempt["delay"] > 0:
                await asyncio.sleep(attempt["delay"])
            
            curr_model = attempt["model"]
            try:
                stream = await client.chat.completions.create(
                    model=curr_model,
                    messages=messages,
                    max_tokens=settings.MAX_TOKENS,
                    temperature=0.2,
                    stream=True,
                )

                token_received = False
                async for chunk in stream:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        token_received = True
                        accumulated_tokens.append(delta.content)
                        yield {"event": "token", "data": {"text": delta.content}}

                if token_received:
                    active_model = curr_model
                    generation_success = True
                    break

            except Exception:
                # Retry loop falls through without emitting raw stack traces
                continue

        # 10. If all attempts failed (quota exhausted / 5xx / timeout)
        if not generation_success:
            if context_chunks:
                yield {"event": "status", "data": {"text": _domain.degraded_note}}
                async for event in self._stream_text(
                    self._degraded_answer(user_query, context_chunks)
                ):
                    yield event
                yield {
                    "event": "done",
                    "data": {
                        "sources": sources,
                        "model": "archive-fallback",
                        "status": "degraded_offline",
                    },
                }
                return
            for word in RESTING_ARCHIVES_MESSAGE.split(" "):
                yield {"event": "token", "data": {"text": word + " "}}
                await asyncio.sleep(0.02)
            yield {
                "event": "done",
                "data": {
                    "sources": [],
                    "model": "rest",
                    "status": "resting"
                }
            }
            return

        full_answer = "".join(accumulated_tokens)

        # 11. Store in LRU cache (answer, legacy source list, structured sources)
        await query_cache.put(cache_key, {
            "text": full_answer,
            "sources": sources,
            "source_payload": sources_payload,
            "model": active_model,
        })

        # 12. Emit done event
        yield {
            "event": "done",
            "data": {
                "sources": sources,
                "model": active_model,
                "status": "success",
            }
        }

    async def _stream_text(
        self, text: str
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Yield a pre-built answer as token events (offline fallbacks)."""
        for word in text.split(" "):
            yield {"event": "token", "data": {"text": word + " "}}
            await asyncio.sleep(0.015)

    def _degraded_answer(
        self, query: str, chunks: List[Dict[str, Any]]
    ) -> str:
        """Prefix extractive archive synthesis with the degraded-service note."""
        note = _domain.degraded_note.strip()
        synthesis = self._synthesize_grounded_answer(query, chunks)
        return f"{note} {synthesis}"

    def _synthesize_grounded_answer(
        self,
        query: str,
        chunks: List[Dict[str, Any]]
    ) -> str:
        """Grounded extractive synthesis for local offline dev mode."""
        if not chunks:
            return UNGROUNDED_REFUSAL_TEXT

        primary = chunks[0]
        text_snip = primary.get("text", "")
        sentences = [s.strip() for s in text_snip.split(". ") if s.strip()]
        first_part = ". ".join(sentences[:3]) + "." if sentences else text_snip[:300]

        response = _domain.offline_primary_template.format(
            title=primary.get("title"), body=first_part
        )

        if len(chunks) > 1:
            sec = chunks[1]
            sec_sentences = [s.strip() for s in sec.get("text", "").split(". ") if s.strip()]
            sec_part = ". ".join(sec_sentences[:2]) + "." if sec_sentences else sec.get("text", "")[:200]
            response += _domain.offline_secondary_template.format(
                section=sec.get("section", "related records"), body=sec_part
            )

        return response
